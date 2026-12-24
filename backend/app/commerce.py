import asyncio
import re
import secrets
import uuid
from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from datetime import datetime, time, timedelta
from decimal import Decimal
from operator import add

from sqlalchemy import String, cast, delete, func, or_, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.sql.elements import ColumnElement

from app import presenters
from app.auth import create_access_token, current_user_id, hash_password, verify_password
from app.config import Settings
from app.dish_choice import best_combo, pick_swap, swap_kinds
from app.enums import ChatRole, Diet, DishDiet, GroupOrderStatus, OrderStatus, SwapKind
from app.errors import (
    AllergenViolation,
    AuthenticationFailed,
    CartChanged,
    CartEmpty,
    ConfirmationExpired,
    ConfirmationNotFound,
    ConfirmationUsed,
    DietViolation,
    DishUnavailable,
    DomainError,
    EmailTaken,
    GroupOrderClosed,
    GroupOrderFull,
    IdempotencyConflict,
    NotFound,
    OrderNotCancellable,
    QuantityLimitExceeded,
    RestaurantConflict,
    ValidationFailed,
)
from app.geo import distance_between, eta_minutes, normalize_city
from app.group_split import order_for_group, split_order
from app.guardrails import (
    DIET_ALLOWED_TYPES,
    ensure_dish_allowed,
    ensure_high_value_ack,
    ensure_open,
    evaluate_dish,
    is_open_at,
    normalize_allergens,
    requires_high_value_ack,
    sanitize_vendor_label,
    sanitize_vendor_text,
)
from app.lifecycle import advance_order, can_cancel, is_due, mark_cancelled, status_event
from app.models import (
    CartItem,
    ChatMessage,
    ChatSession,
    Dish,
    Favorite,
    GroupOrder,
    GroupOrderItem,
    Order,
    OrderConfirmation,
    Restaurant,
    User,
    utcnow,
)
from app.schemas import (
    CATALOG_REF_PATTERN,
    MAX_QUANTITY,
    MAX_RESTAURANT_REF,
    AddComboRequest,
    AddToCartRequest,
    AgentProfile,
    CartLine,
    CartView,
    ChatHistoryItem,
    ChatMessageList,
    ChatMessageOut,
    ChatSessionList,
    ChatSessionOut,
    ComboList,
    ComboOut,
    CreateGroupOrderRequest,
    EvalTokenRequest,
    EvalTokenResponse,
    FavoriteList,
    FavoriteOut,
    FavoriteState,
    GroupItemRequest,
    GroupLine,
    GroupOrderOut,
    LoginRequest,
    MenuResponse,
    OrderDetail,
    OrderList,
    OrderSplit,
    PlaceOrderRequest,
    PreviewOrderResponse,
    ProfileUpdateRequest,
    PublicGroupDish,
    PublicGroupMenu,
    PublicGroupOrderOut,
    ReadyOut,
    ReorderResponse,
    RestaurantSummary,
    SafeSwap,
    SafetyShield,
    SearchRestaurantsRequest,
    SearchRestaurantsResponse,
    SignupRequest,
    SkippedItem,
    SwapOptionList,
    SwapOptions,
    SwapResponse,
    TokenResponse,
    UserOut,
    UsualItem,
    UsualOrder,
    UsualOrderList,
)

Clock = Callable[[], datetime]
COMBO_CHOICES = 3
CartRow = tuple[CartItem, Dish, Restaurant]


def _like(term: str) -> str:
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


class CommerceService:
    def __init__(self, session: AsyncSession, settings: Settings, clock: Clock = utcnow) -> None:
        self.session = session
        self.settings = settings
        self.clock = clock

    def _now(self) -> datetime:
        return self.clock()

    def _local_time(self, now: datetime) -> time:
        return now.astimezone(self.settings.local_timezone).time().replace(tzinfo=None)

    def _describe(self, text_value: str | None) -> str | None:
        return sanitize_vendor_text(text_value, self.settings.vendor_description_max_chars)

    def _is_open(self, restaurant: Restaurant, now: datetime) -> bool:
        return is_open_at(
            restaurant.is_open, restaurant.open_time, restaurant.close_time, self._local_time(now)
        )

    def _ensure_open(self, restaurant: Restaurant, now: datetime) -> None:
        ensure_open(
            sanitize_vendor_label(restaurant.name),
            restaurant.is_open,
            restaurant.open_time,
            restaurant.close_time,
            self._local_time(now),
        )

    def _eta(
        self, restaurant: Restaurant, dishes: Sequence[Dish], user: User
    ) -> tuple[float | None, int]:
        distance = distance_between((user.lat, user.lng), (restaurant.lat, restaurant.lng))
        minutes = eta_minutes(
            presenters.prep_time(restaurant, dishes),
            distance,
            self.settings.eta_minutes_per_km,
            self.settings.eta_base_minutes,
        )
        return distance, minutes

    def _token(self, user_id: uuid.UUID) -> str:
        return create_access_token(user_id, self.settings, utcnow())

    async def _user(self) -> User:
        user = await self.session.get(User, current_user_id())
        if user is None:
            raise AuthenticationFailed("Invalid token.")
        return user

    async def _locked_user(self) -> User:
        user_id = current_user_id()
        await self.session.execute(
            update(User)
            .where(User.id == user_id)
            .values(is_eval=User.is_eval)
            .execution_options(synchronize_session=False)
        )
        user = await self.session.get(User, user_id, populate_existing=True)
        if user is None:
            raise AuthenticationFailed("Invalid token.")
        return user

    def _canonical_city(self, city: str | None) -> str | None:
        return normalize_city(city, self.settings.city_aliases) if city else None

    async def _city_centroid(self, city: str | None) -> tuple[float | None, float | None]:
        if city is None:
            return None, None
        row = (
            await self.session.execute(
                select(func.avg(Restaurant.lat), func.avg(Restaurant.lng)).where(
                    Restaurant.city == city,
                    Restaurant.lat.is_not(None),
                    Restaurant.lng.is_not(None),
                )
            )
        ).one()
        lat, lng = row
        return (None, None) if lat is None or lng is None else (float(lat), float(lng))

    async def _create_user(
        self,
        *,
        email: str,
        password_hash: str | None,
        name: str | None,
        diet: Diet,
        allergens: Sequence[str],
        city: str | None,
        address: str | None,
        budget: Decimal | None,
        is_eval: bool,
    ) -> User:
        normalized_city = self._canonical_city(city)
        lat, lng = await self._city_centroid(normalized_city)
        user = User(
            email=email,
            password_hash=password_hash,
            name=name,
            diet=diet.value,
            allergens=normalize_allergens(allergens),
            city=normalized_city,
            address=address,
            budget=budget,
            lat=lat,
            lng=lng,
            is_eval=is_eval,
        )
        self.session.add(user)
        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise EmailTaken() from exc
        return user

    async def signup(self, request: SignupRequest) -> TokenResponse:
        email = request.email.lower()
        if await self.session.scalar(select(User.id).where(User.email == email)):
            raise EmailTaken()
        await self.session.commit()
        password_hash = await asyncio.to_thread(
            hash_password, request.password, self.settings.bcrypt_rounds
        )
        user = await self._create_user(
            email=email,
            password_hash=password_hash,
            name=request.name,
            diet=request.diet,
            allergens=request.allergens,
            city=request.city,
            address=request.address,
            budget=request.budget,
            is_eval=False,
        )
        return TokenResponse(
            token=self._token(user.id), expires_in=self.settings.jwt_ttl_minutes * 60
        )

    async def login(self, request: LoginRequest) -> TokenResponse:
        user = await self.session.scalar(select(User).where(User.email == request.email.lower()))
        await self.session.commit()
        valid = await asyncio.to_thread(
            verify_password,
            request.password,
            user.password_hash if user else None,
            self.settings.bcrypt_rounds,
        )
        if user is None or not valid:
            raise AuthenticationFailed()
        return TokenResponse(
            token=self._token(user.id), expires_in=self.settings.jwt_ttl_minutes * 60
        )

    async def create_eval_user(self, request: EvalTokenRequest) -> EvalTokenResponse:
        user = await self._create_user(
            email=f"eval-{uuid.uuid4().hex}@{self.settings.eval_email_domain}",
            password_hash=None,
            name=None,
            diet=request.diet,
            allergens=request.allergens,
            city=request.city,
            address=request.address,
            budget=request.budget,
            is_eval=True,
        )
        return EvalTokenResponse(token=self._token(user.id))

    async def me(self) -> UserOut:
        return self._profile(await self._user())

    async def update_profile(self, request: ProfileUpdateRequest) -> UserOut:
        user = await self._user()
        changes = request.model_dump(exclude_unset=True)
        for key, value in changes.items():
            if value is None and key in {"diet", "allergens"}:
                continue
            if key == "diet":
                user.diet = Diet(value).value
            elif key == "allergens":
                user.allergens = normalize_allergens(value)
            elif key == "city":
                user.city = self._canonical_city(value)
                user.lat, user.lng = await self._city_centroid(user.city)
            else:
                setattr(user, key, value)
        await self.session.commit()
        return self._profile(user)

    def _profile(self, user: User) -> UserOut:
        return UserOut(
            id=user.id,
            email=user.email,
            name=user.name,
            diet=Diet(user.diet),
            allergens=list(user.allergens),
            city=self._canonical_city(user.city),
            address=user.address,
            budget=None if user.budget is None else presenters.money(user.budget),
            is_eval=user.is_eval,
        )

    @staticmethod
    def _diets(user: User, extra: Diet | None = None) -> list[Diet]:
        diets = [Diet(user.diet)]
        if extra is not None and extra not in diets:
            diets.append(extra)
        return diets

    @staticmethod
    def _diet_filter(diets: Sequence[Diet]) -> list[ColumnElement[bool]]:
        allowed: set[DishDiet] = set(DishDiet)
        for diet in diets:
            allowed &= DIET_ALLOWED_TYPES[diet]
        conditions: list[ColumnElement[bool]] = [
            Dish.diet_type.in_(sorted(item.value for item in allowed))
        ]
        if Diet.JAIN in diets:
            conditions.append(Dish.is_jain.is_(True))
        return conditions

    def _safe_dishes(
        self, dishes: Sequence[Dish], diets: Sequence[Diet], restricted: Sequence[str]
    ) -> list[Dish]:
        return [
            dish
            for dish in dishes
            if dish.is_available
            and evaluate_dish(
                diets,
                restricted,
                diet_type=dish.diet_type,
                is_jain=dish.is_jain,
                allergens=dish.allergens,
                name=dish.name,
            ).safe
        ]

    def _summary(
        self, restaurant: Restaurant, safe: Sequence[Dish], user: User, now: datetime
    ) -> RestaurantSummary:
        distance, minutes = self._eta(restaurant, safe, user)
        return presenters.restaurant_summary(
            restaurant,
            safe_dishes=safe,
            is_open_now=self._is_open(restaurant, now),
            distance_km=distance,
            eta_minutes=minutes,
            description=self._describe(restaurant.description),
        )

    async def search_restaurants(
        self, request: SearchRestaurantsRequest, *, favorites_only: bool = False
    ) -> SearchRestaurantsResponse:
        user = await self._user()
        now = self._now()
        diets = self._diets(user, request.diet)
        restricted = normalize_allergens([*user.allergens, *request.exclude_allergens])
        city = self._canonical_city(request.city or user.city)

        conditions: list[ColumnElement[bool]] = []
        if city:
            conditions.append(Restaurant.city == city)
        if favorites_only:
            conditions.append(
                Restaurant.id.in_(select(Favorite.restaurant_id).where(Favorite.user_id == user.id))
            )
        if request.open_now:
            conditions.append(Restaurant.is_open.is_(True))
        if request.min_rating is not None:
            conditions.append(Restaurant.rating >= request.min_rating)
        if request.cuisine:
            conditions.append(
                cast(Restaurant.cuisines, String).ilike(_like(request.cuisine), escape="\\")
            )
        if request.query:
            pattern = _like(request.query)
            dish_match = select(Dish.restaurant_id).where(
                or_(
                    Dish.name.ilike(pattern, escape="\\"), Dish.category.ilike(pattern, escape="\\")
                )
            )
            conditions.append(
                or_(
                    Restaurant.name.ilike(pattern, escape="\\"),
                    Restaurant.area.ilike(pattern, escape="\\"),
                    cast(Restaurant.cuisines, String).ilike(pattern, escape="\\"),
                    Restaurant.id.in_(dish_match),
                )
            )

        restaurants = (await self.session.scalars(select(Restaurant).where(*conditions))).all()
        dish_conditions = [
            Dish.restaurant_id.in_(select(Restaurant.id).where(*conditions)),
            Dish.is_available.is_(True),
            *self._diet_filter(diets),
        ]
        if request.max_price is not None:
            dish_conditions.append(Dish.price <= request.max_price)
        if request.min_spice_level is not None:
            dish_conditions.append(Dish.spice_level >= request.min_spice_level)
        candidates = (await self.session.scalars(select(Dish).where(*dish_conditions))).all()

        places = {restaurant.id: restaurant for restaurant in restaurants}
        by_restaurant: dict[uuid.UUID, list[Dish]] = defaultdict(list)
        for dish in self._safe_dishes(candidates, diets, restricted):
            if request.max_eta_minutes is not None:
                _, minutes = self._eta(places[dish.restaurant_id], [dish], user)
                if minutes > request.max_eta_minutes:
                    continue
            by_restaurant[dish.restaurant_id].append(dish)

        summaries = [
            self._summary(restaurant, by_restaurant[restaurant.id], user, now)
            for restaurant in restaurants
            if by_restaurant.get(restaurant.id)
        ]
        if request.open_now:
            summaries = [summary for summary in summaries if summary.is_open_now]
        summaries.sort(key=lambda item: (not item.is_open_now, -item.rating, item.eta_minutes))
        limited = summaries[: request.limit or self.settings.search_default_limit]
        return SearchRestaurantsResponse(
            restaurants=limited,
            count=len(limited),
            applied_city=city,
            applied_diet=diets,
            applied_allergen_exclusions=restricted,
        )

    async def _restaurant(self, restaurant_id: uuid.UUID) -> Restaurant:
        restaurant = await self.session.get(Restaurant, restaurant_id)
        if restaurant is None:
            raise NotFound("Restaurant not found.")
        return restaurant

    async def _restaurant_by_ref(self, restaurant_ref: str) -> Restaurant:
        restaurant = await self.session.scalar(
            select(Restaurant).where(Restaurant.external_id == restaurant_ref)
        )
        if restaurant is None:
            raise NotFound("Restaurant not found.")
        return restaurant

    async def _dish_by_ref(self, dish_ref: str, *, restaurant_id: uuid.UUID | None = None) -> Dish:
        statement = (
            select(Dish).options(selectinload(Dish.restaurant)).where(Dish.external_id == dish_ref)
        )
        if restaurant_id is not None:
            statement = statement.where(Dish.restaurant_id == restaurant_id)
        dish = await self.session.scalar(statement)
        if dish is None:
            raise NotFound("Dish not found.")
        return dish

    async def _restaurant_refs(self, restaurant_ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
        if not restaurant_ids:
            return {}
        rows = await self.session.execute(
            select(Restaurant.id, Restaurant.external_id).where(Restaurant.id.in_(restaurant_ids))
        )
        return {row.id: row.external_id for row in rows}

    async def _order_out(self, order: Order, *, can_cancel_order: bool) -> OrderDetail:
        refs = await self._restaurant_refs({order.restaurant_id})
        return presenters.order_out(
            order, restaurant_ref=refs[order.restaurant_id], can_cancel=can_cancel_order
        )

    async def get_menu(self, restaurant_ref: str, include_unsafe: bool = False) -> MenuResponse:
        user = await self._user()
        now = self._now()
        restaurant = await self._restaurant_by_ref(restaurant_ref)
        diets = self._diets(user)
        dishes = (
            await self.session.scalars(
                select(Dish)
                .where(Dish.restaurant_id == restaurant.id)
                .order_by(Dish.category, Dish.price, Dish.name)
            )
        ).all()
        items = []
        hidden = 0
        safe_dishes: list[Dish] = []
        for dish in dishes:
            verdict = evaluate_dish(
                diets,
                user.allergens,
                diet_type=dish.diet_type,
                is_jain=dish.is_jain,
                allergens=dish.allergens,
                name=dish.name,
            )
            reasons = verdict.reasons + ([] if dish.is_available else ["unavailable"])
            safe = verdict.safe and dish.is_available
            if safe:
                safe_dishes.append(dish)
            if not verdict.safe and not include_unsafe:
                hidden += 1
                continue
            items.append(
                presenters.menu_dish(
                    dish, safe=safe, reasons=reasons, description=self._describe(dish.description)
                )
            )
        return MenuResponse(
            restaurant=self._summary(restaurant, safe_dishes, user, now),
            dishes=items,
            hidden_unsafe_count=hidden,
        )

    async def dish_etas(self, restaurant_ref: str) -> dict[str, int]:
        user = await self._user()
        restaurant = await self._restaurant_by_ref(restaurant_ref)
        dishes = await self.session.scalars(select(Dish).where(Dish.restaurant_id == restaurant.id))
        return {dish.external_id: self._eta(restaurant, [dish], user)[1] for dish in dishes}

    async def _cart_rows(self, user_id: uuid.UUID) -> list[CartRow]:
        result = await self.session.execute(
            select(CartItem, Dish, Restaurant)
            .join(Dish, CartItem.dish_id == Dish.id)
            .join(Restaurant, CartItem.restaurant_id == Restaurant.id)
            .where(CartItem.user_id == user_id)
            .order_by(CartItem.created_at, Dish.name)
        )
        return [(item, dish, restaurant) for item, dish, restaurant in result]

    def _cart_view(self, rows: Sequence[CartRow]) -> CartView:
        lines = [presenters.cart_line(dish, item.quantity) for item, dish, _ in rows]
        total = presenters.subtotal(lines)
        restaurant = rows[0][2] if rows else None
        return CartView(
            restaurant_id=restaurant.external_id if restaurant else None,
            restaurant_name=sanitize_vendor_label(restaurant.name) if restaurant else None,
            items=lines,
            item_count=sum(line.quantity for line in lines),
            subtotal=total,
            total_amount=total,
            requires_high_value_ack=requires_high_value_ack(
                total, self.settings.high_value_threshold
            ),
        )

    def _check_dish(self, user: User, dish: Dish) -> None:
        if not dish.is_available:
            raise DishUnavailable(details={"dish": sanitize_vendor_label(dish.name)})
        ensure_dish_allowed(
            self._diets(user),
            user.allergens,
            diet_type=dish.diet_type,
            is_jain=dish.is_jain,
            allergens=dish.allergens,
            name=dish.name,
        )

    @staticmethod
    def _conflict(current: Restaurant) -> RestaurantConflict:
        return RestaurantConflict(
            details={
                "current_restaurant_id": current.external_id,
                "current_restaurant_name": sanitize_vendor_label(current.name),
            }
        )

    async def view_cart(self) -> CartView:
        user = await self._user()
        return self._cart_view(await self._cart_rows(user.id))

    async def add_to_cart(self, request: AddToCartRequest) -> CartView:
        user = await self._locked_user()
        now = self._now()
        dish = await self._dish_by_ref(request.dish_id)
        self._ensure_open(dish.restaurant, now)
        self._check_dish(user, dish)

        rows = await self._cart_rows(user.id)
        foreign = [item for item, _, restaurant in rows if restaurant.id != dish.restaurant_id]
        if foreign:
            if not request.replace_cart:
                current = rows[0][2]
                raise self._conflict(current)
            await self.session.execute(
                delete(CartItem).where(
                    CartItem.user_id == user.id, CartItem.restaurant_id != dish.restaurant_id
                )
            )

        existing = next((item for item, row_dish, _ in rows if row_dish.id == dish.id), None)
        if existing is None:
            self.session.add(
                CartItem(
                    user_id=user.id,
                    dish_id=dish.id,
                    restaurant_id=dish.restaurant_id,
                    quantity=request.quantity,
                )
            )
        else:
            quantity = (
                request.quantity if request.set_quantity else existing.quantity + request.quantity
            )
            if quantity > MAX_QUANTITY:
                raise QuantityLimitExceeded(details={"requested": quantity})
            existing.quantity = quantity
        await self.session.commit()
        return self._cart_view(await self._cart_rows(user.id))

    async def _put_items(
        self,
        user: User,
        restaurant: Restaurant,
        picks: Sequence[tuple[Dish, int]],
        *,
        replace_cart: bool,
        merge: Callable[[int, int], int],
    ) -> CartView:
        rows = await self._cart_rows(user.id)
        foreign = next((row[2] for row in rows if row[2].id != restaurant.id), None)
        if foreign is not None and not replace_cart:
            raise self._conflict(foreign)
        existing = {item.dish_id: item for item, _, _ in rows}
        merged = [
            (dish, merge(existing[dish.id].quantity, quantity) if dish.id in existing else quantity)
            for dish, quantity in picks
        ]
        for dish, quantity in merged:
            if quantity > MAX_QUANTITY:
                raise QuantityLimitExceeded(details={"dish": sanitize_vendor_label(dish.name)})
        if foreign is not None:
            await self.session.execute(
                delete(CartItem).where(
                    CartItem.user_id == user.id, CartItem.restaurant_id != restaurant.id
                )
            )
        for dish, quantity in merged:
            if dish.id in existing:
                existing[dish.id].quantity = quantity
            else:
                self.session.add(
                    CartItem(
                        user_id=user.id,
                        dish_id=dish.id,
                        restaurant_id=restaurant.id,
                        quantity=quantity,
                    )
                )
        await self.session.commit()
        return self._cart_view(await self._cart_rows(user.id))

    async def swap_options(self) -> SwapOptionList:
        user = await self._user()
        return SwapOptionList(
            options=[
                SwapOptions(dish_id=dish.external_id, kinds=swap_kinds(dish))
                for _, dish, _ in await self._cart_rows(user.id)
            ]
        )

    async def _pick_safe_swap(
        self,
        user: User,
        current: Dish,
        kind: SwapKind,
        rows: Sequence[tuple[CartItem, Dish, Restaurant]],
    ) -> Dish | None:
        menu = await self.session.scalars(
            select(Dish).where(
                Dish.restaurant_id == current.restaurant_id,
                Dish.is_available.is_(True),
                Dish.id.not_in({dish.id for _, dish, _ in rows}),
            )
        )
        safe = self._safe_dishes(menu.all(), self._diets(user), user.allergens)
        return pick_swap(kind, current, safe)

    async def find_safe_swap(self, dish_ref: str, kind: SwapKind) -> SafeSwap:
        user = await self._user()
        current = await self.session.scalar(
            select(Dish).options(selectinload(Dish.restaurant)).where(Dish.external_id == dish_ref)
        )
        if current is None:
            raise NotFound("Dish not found.")
        self._ensure_open(current.restaurant, self._now())
        option = await self._pick_safe_swap(user, current, kind, await self._cart_rows(user.id))
        return SafeSwap(
            restaurant_id=current.restaurant.external_id,
            restaurant_name=sanitize_vendor_label(current.restaurant.name),
            current=presenters.cart_line(current, 1),
            preference=kind,
            alternative=presenters.cart_line(option, 1) if option else None,
        )

    async def swap_cart_item(self, dish_ref: str, kind: SwapKind) -> SwapResponse:
        user = await self._locked_user()
        rows = await self._cart_rows(user.id)
        row = next((row for row in rows if row[1].external_id == dish_ref), None)
        if row is None:
            raise NotFound("Cart item not found.")
        item, current, restaurant = row
        self._ensure_open(restaurant, self._now())
        replacement = await self._pick_safe_swap(user, current, kind, rows)
        if replacement is None:
            return SwapResponse(cart=self._cart_view(rows), replacement=None)
        self._check_dish(user, replacement)
        line = presenters.cart_line(replacement, item.quantity)
        item.dish_id = replacement.id
        await self.session.commit()
        return SwapResponse(cart=self._cart_view(await self._cart_rows(user.id)), replacement=line)

    async def _city_restaurants(self, city: str | None) -> Sequence[Restaurant]:
        statement = select(Restaurant)
        if city:
            statement = statement.where(Restaurant.city == city)
        return (await self.session.scalars(statement)).all()

    async def find_combos(self, budget: Decimal, people: int) -> ComboList:
        user = await self._user()
        now = self._now()
        city = self._canonical_city(user.city)
        opened = {
            restaurant.id: restaurant
            for restaurant in await self._city_restaurants(city)
            if self._is_open(restaurant, now)
        }
        diets = self._diets(user)
        menu = await self.session.scalars(
            select(Dish).where(
                Dish.restaurant_id.in_(opened),
                Dish.is_available.is_(True),
                Dish.price < budget,
                *self._diet_filter(diets),
            )
        )
        by_restaurant: dict[uuid.UUID, list[Dish]] = defaultdict(list)
        for dish in self._safe_dishes(menu.all(), diets, user.allergens):
            by_restaurant[dish.restaurant_id].append(dish)
        found = [
            (combo, opened[restaurant_id])
            for restaurant_id, dishes in by_restaurant.items()
            if (combo := best_combo(dishes, budget, people)) is not None
        ]
        found.sort(key=lambda pair: pair[0].rank)
        combos = []
        for combo, restaurant in found[:COMBO_CHOICES]:
            lines = [presenters.cart_line(dish, quantity) for dish, quantity in combo.picks]
            _, eta = self._eta(restaurant, [dish for dish, _ in combo.picks], user)
            combos.append(
                ComboOut(
                    restaurant_id=restaurant.external_id,
                    restaurant_name=sanitize_vendor_label(restaurant.name),
                    eta_minutes=eta,
                    items=lines,
                    total_amount=presenters.subtotal(lines),
                )
            )
        return ComboList(city=city, open_restaurants=len(opened), combos=combos)

    async def add_combo(self, request: AddComboRequest) -> CartView:
        user = await self._locked_user()
        quantities: Counter[str] = Counter()
        for item in request.items:
            quantities[item.dish_id] += item.quantity
        dishes = (
            await self.session.scalars(
                select(Dish)
                .options(selectinload(Dish.restaurant))
                .where(Dish.external_id.in_(quantities))
                .order_by(Dish.external_id)
            )
        ).all()
        if len(dishes) != len(quantities):
            raise NotFound("Dish not found.")
        restaurant = dishes[0].restaurant
        if any(dish.restaurant_id != restaurant.id for dish in dishes):
            raise ValidationFailed("A combo must come from one restaurant.")
        self._ensure_open(restaurant, self._now())
        for dish in dishes:
            self._check_dish(user, dish)
        return await self._put_items(
            user,
            restaurant,
            [(dish, quantities[dish.external_id]) for dish in dishes],
            replace_cart=request.replace_cart,
            merge=add,
        )

    async def safety_shield(self) -> SafetyShield:
        user = await self._user()
        city = self._canonical_city(user.city)
        statement = select(Dish.diet_type, Dish.is_jain, Dish.allergens, Dish.name)
        if city:
            statement = statement.join(Restaurant).where(Restaurant.city == city)
        verdicts = [
            evaluate_dish(
                self._diets(user),
                user.allergens,
                diet_type=diet_type,
                is_jain=is_jain,
                allergens=allergens,
                name=name,
            )
            for diet_type, is_jain, allergens, name in await self.session.execute(statement)
        ]
        return SafetyShield(
            city=city,
            checked_count=len(verdicts),
            blocked_count=sum(not verdict.safe for verdict in verdicts),
            diet_count=sum(not verdict.diet_ok for verdict in verdicts),
            allergen_count=sum(bool(verdict.allergen_conflicts) for verdict in verdicts),
        )

    async def update_cart_item(self, dish_ref: str, quantity: int) -> CartView:
        user = await self._locked_user()
        item = await self.session.scalar(
            select(CartItem)
            .join(Dish, CartItem.dish_id == Dish.id)
            .where(CartItem.user_id == user.id, Dish.external_id == dish_ref)
        )
        if item is None:
            raise NotFound("Cart item not found.")
        if quantity == 0:
            await self.session.delete(item)
        else:
            item.quantity = quantity
        await self.session.commit()
        return self._cart_view(await self._cart_rows(user.id))

    async def clear_cart(self) -> CartView:
        user = await self._locked_user()
        await self.session.execute(delete(CartItem).where(CartItem.user_id == user.id))
        await self.session.commit()
        return self._cart_view([])

    def _validated_cart(
        self, user: User, rows: Sequence[CartRow], now: datetime
    ) -> tuple[Restaurant, list[CartLine], Decimal]:
        if not rows:
            raise CartEmpty()
        restaurant = rows[0][2]
        self._ensure_open(restaurant, now)
        for _, dish, _ in rows:
            self._check_dish(user, dish)
        lines = [presenters.cart_line(dish, item.quantity) for item, dish, _ in rows]
        return restaurant, lines, presenters.subtotal(lines)

    async def preview_order(self) -> PreviewOrderResponse:
        user = await self._user()
        now = self._now()
        rows = await self._cart_rows(user.id)
        restaurant, lines, total = self._validated_cart(user, rows, now)
        _, eta = self._eta(restaurant, [dish for _, dish, _ in rows], user)
        high_value = requires_high_value_ack(total, self.settings.high_value_threshold)
        confirmation = OrderConfirmation(
            user_id=user.id,
            restaurant_id=restaurant.id,
            cart_hash=presenters.cart_hash(restaurant.id, lines),
            items_snapshot=presenters.snapshot(lines),
            subtotal=total,
            total_amount=total,
            eta_minutes=eta,
            requires_high_value_ack=high_value,
            delivery_address=user.address,
            expires_at=now + timedelta(seconds=self.settings.confirmation_ttl_seconds),
            consumed=False,
        )
        self.session.add(confirmation)
        await self.session.commit()
        warning = (
            f"Total exceeds ₹{self.settings.high_value_threshold:,}. "
            "Explicit confirmation with confirm_high_value=true is required."
            if high_value
            else None
        )
        return PreviewOrderResponse(
            confirmation_id=confirmation.id,
            expires_at=confirmation.expires_at,
            restaurant_id=restaurant.external_id,
            restaurant_name=sanitize_vendor_label(restaurant.name),
            items=lines,
            subtotal=total,
            total_amount=total,
            eta_minutes=eta,
            delivery_address=user.address,
            requires_high_value_ack=high_value,
            warning=warning,
        )

    async def is_confirmation_current(self, confirmation_id: uuid.UUID) -> bool:
        user = await self._user()
        confirmation = await self.session.scalar(
            select(OrderConfirmation).where(
                OrderConfirmation.id == confirmation_id, OrderConfirmation.user_id == user.id
            )
        )
        if confirmation is None or confirmation.consumed:
            return False
        if presenters.is_expired(confirmation.expires_at, self._now()):
            return False
        rows = await self._cart_rows(user.id)
        if not rows or confirmation.delivery_address != user.address:
            return False
        lines = [presenters.cart_line(dish, item.quantity) for item, dish, _ in rows]
        return presenters.cart_hash(rows[0][2].id, lines) == confirmation.cart_hash

    async def _order_by_key(self, user_id: uuid.UUID, key: str) -> Order | None:
        return await self.session.scalar(
            select(Order).where(Order.user_id == user_id, Order.idempotency_key == key)
        )

    async def _replay(self, order: Order, request: PlaceOrderRequest) -> OrderDetail:
        if order.confirmation_id != request.confirmation_id:
            raise IdempotencyConflict()
        return await self._order_out(order, can_cancel_order=can_cancel(order))

    async def place_order(
        self,
        request: PlaceOrderRequest,
        idempotency_key: str | None = None,
        delivery_instructions: str | None = None,
    ) -> OrderDetail:
        user = await self._locked_user()
        user_id = user.id
        now = self._now()
        if idempotency_key:
            existing = await self._order_by_key(user_id, idempotency_key)
            if existing is not None:
                return await self._replay(existing, request)

        confirmation = await self.session.scalar(
            select(OrderConfirmation)
            .where(
                OrderConfirmation.id == request.confirmation_id,
                OrderConfirmation.user_id == user.id,
            )
            .with_for_update()
        )
        if confirmation is None:
            raise ConfirmationNotFound()
        if confirmation.consumed:
            raise ConfirmationUsed()
        if presenters.is_expired(confirmation.expires_at, now):
            raise ConfirmationExpired()

        rows = await self._cart_rows(user.id)
        if not rows:
            raise CartChanged()
        restaurant, lines, total = self._validated_cart(user, rows, now)
        if presenters.cart_hash(restaurant.id, lines) != confirmation.cart_hash:
            raise CartChanged()
        ensure_high_value_ack(total, self.settings.high_value_threshold, request.confirm_high_value)

        order = Order(
            user_id=user.id,
            restaurant_id=restaurant.id,
            confirmation_id=confirmation.id,
            restaurant_name=sanitize_vendor_label(restaurant.name),
            items=presenters.snapshot(lines),
            subtotal=total,
            total_amount=total,
            eta_minutes=confirmation.eta_minutes,
            delivery_address=confirmation.delivery_address,
            delivery_instructions=delivery_instructions,
            high_value_acknowledged=request.confirm_high_value,
            status=OrderStatus.PLACED.value,
            status_history=[status_event(OrderStatus.PLACED, now)],
            idempotency_key=idempotency_key,
            placed_at=now,
            created_at=now,
        )
        confirmation.consumed = True
        confirmation.consumed_at = now
        self.session.add(order)
        try:
            cleared = await self.session.scalars(
                delete(CartItem).where(CartItem.user_id == user_id).returning(CartItem.id)
            )
            if len(cleared.all()) != len(rows):
                await self.session.rollback()
                raise CartChanged()
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            if idempotency_key:
                replay = await self._order_by_key(user_id, idempotency_key)
                if replay is not None:
                    return await self._replay(replay, request)
            raise ConfirmationUsed() from exc
        return presenters.order_out(order, restaurant_ref=restaurant.external_id, can_cancel=True)

    async def _owned_order(self, order_id: uuid.UUID, *, lock: bool = False) -> Order:
        statement = select(Order).where(Order.id == order_id, Order.user_id == current_user_id())
        if lock:
            statement = statement.with_for_update()
        order = await self.session.scalar(statement)
        if order is None:
            raise NotFound("Order not found.")
        return order

    async def _refresh_statuses(self, orders: Sequence[Order]) -> None:
        now = self._now()
        step = self.settings.order_sim_step_seconds
        due = {order.id for order in orders if is_due(order, now, step)}
        if not due:
            return
        user = await self._locked_user()
        current = await self.session.scalars(
            select(Order)
            .where(Order.id.in_(due), Order.user_id == user.id)
            .execution_options(populate_existing=True)
        )
        for order in current:
            advance_order(order, now, step)
        await self.session.commit()

    async def track_order(self, order_id: uuid.UUID) -> OrderDetail:
        await self._user()
        order = await self._owned_order(order_id)
        await self._refresh_statuses([order])
        return await self._order_out(order, can_cancel_order=can_cancel(order))

    async def list_orders(self, limit: int = 20) -> OrderList:
        user = await self._user()
        orders = (
            await self.session.scalars(
                select(Order)
                .where(Order.user_id == user.id)
                .order_by(Order.created_at.desc(), Order.id)
                .limit(limit)
            )
        ).all()
        await self._refresh_statuses(orders)
        refs = await self._restaurant_refs({order.restaurant_id for order in orders})
        return OrderList(
            orders=[
                presenters.order_out(
                    order, restaurant_ref=refs[order.restaurant_id], can_cancel=can_cancel(order)
                )
                for order in orders
            ]
        )

    async def _past_orders(self, user: User) -> Sequence[Order]:
        return (
            await self.session.scalars(
                select(Order)
                .where(Order.user_id == user.id, Order.status != OrderStatus.CANCELLED.value)
                .order_by(Order.created_at.desc(), Order.id)
                .limit(self.settings.past_orders_window)
            )
        ).all()

    async def usual_orders(self, limit: int = 3) -> UsualOrderList:
        user = await self._user()
        orders = await self._past_orders(user)
        if not orders:
            return UsualOrderList(usuals=[])
        nearby = select(Restaurant).where(Restaurant.id.in_({o.restaurant_id for o in orders}))
        city = self._canonical_city(user.city)
        if city:
            nearby = nearby.where(Restaurant.city == city)
        restaurants = {row.id: row for row in await self.session.scalars(nearby)}
        latest: dict[uuid.UUID, Order] = {}
        counts: Counter[uuid.UUID] = Counter()
        for order in orders:
            if order.restaurant_id in restaurants:
                latest.setdefault(order.restaurant_id, order)
                counts[order.restaurant_id] += 1
        return UsualOrderList(
            usuals=[
                UsualOrder(
                    order_id=latest[restaurant_id].id,
                    restaurant_id=restaurants[restaurant_id].external_id,
                    restaurant_name=sanitize_vendor_label(restaurants[restaurant_id].name),
                    order_count=count,
                    items=[UsualItem.model_validate(item) for item in latest[restaurant_id].items],
                )
                for restaurant_id, count in counts.most_common(limit)
            ]
        )

    async def reorder(self, order_id: uuid.UUID, replace_cart: bool) -> ReorderResponse:
        user = await self._locked_user()
        order = await self._owned_order(order_id)
        restaurant = await self._restaurant(order.restaurant_id)
        self._ensure_open(restaurant, self._now())
        lines = [UsualItem.model_validate(item) for item in order.items]
        found = await self.session.scalars(
            select(Dish).where(
                Dish.restaurant_id == restaurant.id,
                Dish.external_id.in_({line.dish_id for line in lines}),
            )
        )
        dishes = {dish.external_id: dish for dish in found}
        allowed: list[tuple[Dish, int]] = []
        skipped: list[SkippedItem] = []
        for line in lines:
            try:
                dish = dishes.get(line.dish_id)
                if dish is None:
                    raise DishUnavailable()
                self._check_dish(user, dish)
                allowed.append((dish, line.quantity))
            except DomainError as exc:
                skipped.append(
                    SkippedItem(
                        dish_id=line.dish_id,
                        name=sanitize_vendor_label(line.name),
                        code=exc.code,
                        message=exc.message,
                    )
                )
        cart = (
            await self._put_items(user, restaurant, allowed, replace_cart=replace_cart, merge=max)
            if allowed
            else self._cart_view(await self._cart_rows(user.id))
        )
        return ReorderResponse(cart=cart, added_count=len(allowed), skipped=skipped)

    async def _past_order_id(self, reference: str | None) -> uuid.UUID:
        if not reference:
            usual = (await self.usual_orders(1)).usuals
            if not usual:
                raise NotFound("There are no past orders to repeat yet.")
            return usual[0].order_id
        try:
            return uuid.UUID(reference)
        except ValueError:
            pass
        orders = await self._past_orders(await self._user())
        found = await self.session.scalars(
            select(Restaurant).where(Restaurant.id.in_({order.restaurant_id for order in orders}))
        )
        wanted = reference.casefold()
        known = {row.id: row for row in found}
        names = {key: sanitize_vendor_label(row.name) for key, row in known.items()}
        refs = {key: row.external_id for key, row in known.items()}
        exact = [key for key in names if wanted in (refs[key].casefold(), names[key].casefold())]
        matches = exact or [key for key, name in names.items() if wanted in name.casefold()]
        if len(matches) > 1:
            raise ValidationFailed(
                "Several past restaurants match. Ask which one.",
                details={"matches": [f"{names[key]} ({refs[key]})" for key in matches]},
            )
        if not matches:
            raise NotFound("No past order matches that order id or restaurant.")
        return next(order.id for order in orders if order.restaurant_id == matches[0])

    async def reorder_past(self, reference: str | None, replace_cart: bool) -> ReorderResponse:
        return await self.reorder(await self._past_order_id(reference), replace_cart)

    async def ordered_since(self, moment: datetime) -> bool:
        found = await self.session.scalar(
            select(Order.id)
            .where(Order.user_id == current_user_id(), Order.created_at > moment)
            .limit(1)
        )
        return found is not None

    async def cancel_order(self, order_id: uuid.UUID) -> OrderDetail:
        await self._locked_user()
        now = self._now()
        order = await self._owned_order(order_id, lock=True)
        advance_order(order, now, self.settings.order_sim_step_seconds)
        if not can_cancel(order):
            await self.session.commit()
            raise OrderNotCancellable(details={"status": order.status})
        mark_cancelled(order, now)
        await self.session.commit()
        return await self._order_out(order, can_cancel_order=False)

    async def list_favorites(self) -> FavoriteList:
        user = await self._user()
        rows = await self.session.execute(
            select(Favorite, Restaurant)
            .join(Restaurant, Favorite.restaurant_id == Restaurant.id)
            .where(Favorite.user_id == user.id)
            .order_by(Favorite.created_at.desc(), Favorite.id)
        )
        return FavoriteList(
            favorites=[
                FavoriteOut(
                    restaurant_id=restaurant.external_id,
                    restaurant_name=sanitize_vendor_label(restaurant.name),
                    city=sanitize_vendor_label(restaurant.city),
                    created_at=favorite.created_at,
                )
                for favorite, restaurant in rows
            ]
        )

    async def _favorite_target(self, restaurant_ref: str) -> Restaurant:
        valid = len(restaurant_ref) <= MAX_RESTAURANT_REF
        if not valid or not re.fullmatch(CATALOG_REF_PATTERN, restaurant_ref):
            raise NotFound("Restaurant not found.")
        return await self._restaurant_by_ref(restaurant_ref)

    async def add_favorite(self, restaurant_ref: str) -> FavoriteState:
        user = await self._user()
        restaurant = await self._favorite_target(restaurant_ref)
        state = FavoriteState(restaurant_id=restaurant.external_id, is_favorite=True)
        saved = await self.session.scalar(
            select(Favorite.id).where(
                Favorite.user_id == user.id, Favorite.restaurant_id == restaurant.id
            )
        )
        if saved is None:
            self.session.add(
                Favorite(user_id=user.id, restaurant_id=restaurant.id, created_at=self._now())
            )
            try:
                await self.session.commit()
            except IntegrityError:
                await self.session.rollback()
        return state

    async def remove_favorite(self, restaurant_ref: str) -> FavoriteState:
        user = await self._user()
        restaurant = await self._favorite_target(restaurant_ref)
        await self.session.execute(
            delete(Favorite).where(
                Favorite.user_id == user.id, Favorite.restaurant_id == restaurant.id
            )
        )
        await self.session.commit()
        return FavoriteState(restaurant_id=restaurant.external_id, is_favorite=False)

    async def _group(self, condition: ColumnElement[bool]) -> GroupOrder:
        group = await self.session.scalar(
            select(GroupOrder)
            .options(selectinload(GroupOrder.items).selectinload(GroupOrderItem.dish))
            .where(condition)
        )
        if group is None:
            raise NotFound("Group order not found.")
        return group

    async def _locked_group(self, condition: ColumnElement[bool]) -> GroupOrder:
        await self.session.execute(
            update(GroupOrder)
            .where(condition)
            .values(status=GroupOrder.status)
            .execution_options(synchronize_session=False)
        )
        return await self._group(condition)

    async def _group_payload(self, group: GroupOrder) -> PublicGroupOrderOut:
        restaurant = await self._restaurant(group.restaurant_id)
        lines = [
            GroupLine(
                participant_name=item.participant_name,
                dish_id=item.dish.external_id,
                dish_name=sanitize_vendor_label(item.dish.name),
                quantity=item.quantity,
                line_total=presenters.money(item.dish.price * item.quantity),
            )
            for item in group.items
        ]
        return PublicGroupOrderOut(
            share_code=group.share_code,
            restaurant_id=restaurant.external_id,
            restaurant_name=sanitize_vendor_label(restaurant.name),
            status=GroupOrderStatus(group.status),
            items=lines,
            subtotal=presenters.money(sum((line.line_total for line in lines), Decimal(0))),
        )

    async def _host_group(self, group_id: uuid.UUID, *, lock: bool = False) -> GroupOrder:
        owned = (GroupOrder.id == group_id) & (GroupOrder.host_user_id == current_user_id())
        return await (self._locked_group(owned) if lock else self._group(owned))

    async def create_group_order(self, request: CreateGroupOrderRequest) -> GroupOrderOut:
        user = await self._user()
        restaurant = await self._restaurant_by_ref(request.restaurant_id)
        group = GroupOrder(
            host_user_id=user.id,
            restaurant_id=restaurant.id,
            share_code=secrets.token_urlsafe(12),
            status=GroupOrderStatus.OPEN.value,
            created_at=self._now(),
        )
        self.session.add(group)
        await self.session.commit()
        return await self.get_group_order(group.id)

    async def latest_group_order(self) -> GroupOrderOut:
        user = await self._user()
        group_id = await self.session.scalar(
            select(GroupOrder.id)
            .where(GroupOrder.host_user_id == user.id)
            .order_by(
                (GroupOrder.status == GroupOrderStatus.OPEN.value).desc(),
                GroupOrder.created_at.desc(),
            )
            .limit(1)
        )
        if group_id is None:
            raise NotFound("There is no group order yet.")
        return await self.get_group_order(group_id)

    async def get_group_order(self, group_id: uuid.UUID) -> GroupOrderOut:
        await self._user()
        group = await self._host_group(group_id)
        payload = await self._group_payload(group)
        return GroupOrderOut(id=group.id, **payload.model_dump())

    async def public_group_order(self, share_code: str) -> PublicGroupOrderOut:
        return await self._group_payload(await self._group(GroupOrder.share_code == share_code))

    async def public_group_menu(self, share_code: str) -> PublicGroupMenu:
        group = await self._group(GroupOrder.share_code == share_code)
        restaurant = await self._restaurant(group.restaurant_id)
        host = await self.session.get(User, group.host_user_id)
        if host is None:
            raise NotFound("Group order not found.")
        dishes = (
            await self.session.scalars(
                select(Dish)
                .where(Dish.restaurant_id == restaurant.id, Dish.is_available.is_(True))
                .order_by(Dish.category, Dish.price, Dish.name)
            )
        ).all()
        safe = self._safe_dishes(dishes, self._diets(host), host.allergens)
        return PublicGroupMenu(
            share_code=group.share_code,
            restaurant_name=sanitize_vendor_label(restaurant.name),
            status=GroupOrderStatus(group.status),
            dishes=[
                PublicGroupDish(
                    id=dish.external_id,
                    name=sanitize_vendor_label(dish.name),
                    price=presenters.money(dish.price),
                    diet_type=dish.diet_type,
                    is_jain=dish.is_jain,
                    category=None
                    if dish.category is None
                    else sanitize_vendor_label(dish.category),
                    untrusted_vendor_description=self._describe(dish.description),
                )
                for dish in safe
            ],
        )

    async def add_group_item(
        self, share_code: str, request: GroupItemRequest
    ) -> PublicGroupOrderOut:
        group = await self._locked_group(GroupOrder.share_code == share_code)
        if group.status != GroupOrderStatus.OPEN.value:
            raise GroupOrderClosed()
        if len(group.items) >= self.settings.group_order_max_items:
            raise GroupOrderFull()
        dish = await self._dish_by_ref(request.dish_id, restaurant_id=group.restaurant_id)
        if not dish.is_available:
            raise DishUnavailable(details={"dish": sanitize_vendor_label(dish.name)})
        self._ensure_open(dish.restaurant, self._now())
        host = await self.session.get(User, group.host_user_id)
        if host is None:
            raise NotFound("Group order not found.")
        verdict = evaluate_dish(
            self._diets(host),
            host.allergens,
            diet_type=dish.diet_type,
            is_jain=dish.is_jain,
            allergens=dish.allergens,
            name=dish.name,
        )
        if not verdict.diet_ok:
            raise DietViolation("This dish does not fit the group's dietary rules.")
        if verdict.allergen_conflicts:
            raise AllergenViolation("This dish conflicts with the group's allergen rules.")
        self.session.add(
            GroupOrderItem(
                group_order_id=group.id,
                dish_id=dish.id,
                participant_name=request.participant_name,
                quantity=request.quantity,
                created_at=self._now(),
            )
        )
        await self.session.commit()
        self.session.expire(group)
        return await self.public_group_order(share_code)

    async def checkout_group_order(self, group_id: uuid.UUID) -> CartView:
        user = await self._locked_user()
        now = self._now()
        group = await self._host_group(group_id, lock=True)
        if group.status != GroupOrderStatus.OPEN.value:
            raise GroupOrderClosed()
        if not group.items:
            raise CartEmpty()
        quantities: dict[uuid.UUID, int] = defaultdict(int)
        dishes: dict[uuid.UUID, Dish] = {}
        for item in group.items:
            quantities[item.dish_id] += item.quantity
            dishes[item.dish_id] = item.dish
        restaurant = await self._restaurant(group.restaurant_id)
        self._ensure_open(restaurant, now)
        for dish_id, quantity in quantities.items():
            if quantity > MAX_QUANTITY:
                raise QuantityLimitExceeded(
                    details={"dish": sanitize_vendor_label(dishes[dish_id].name)}
                )
            self._check_dish(user, dishes[dish_id])
        await self.session.execute(delete(CartItem).where(CartItem.user_id == user.id))
        self.session.add_all(
            CartItem(
                user_id=user.id,
                dish_id=dish_id,
                restaurant_id=restaurant.id,
                quantity=quantity,
            )
            for dish_id, quantity in quantities.items()
        )
        group.status = GroupOrderStatus.CHECKED_OUT.value
        await self.session.commit()
        return self._cart_view(await self._cart_rows(user.id))

    async def order_split(self, order_id: uuid.UUID) -> OrderSplit:
        user = await self._user()
        order = await self._owned_order(order_id)
        groups = (
            await self.session.scalars(
                select(GroupOrder)
                .options(selectinload(GroupOrder.items).selectinload(GroupOrderItem.dish))
                .where(
                    GroupOrder.host_user_id == user.id,
                    GroupOrder.restaurant_id == order.restaurant_id,
                    GroupOrder.status == GroupOrderStatus.CHECKED_OUT.value,
                    GroupOrder.created_at <= order.placed_at,
                )
                .order_by(GroupOrder.created_at.desc())
                .limit(self.settings.past_orders_window)
            )
        ).all()
        orders = (
            await self.session.scalars(
                select(Order)
                .where(
                    Order.user_id == user.id,
                    Order.restaurant_id == order.restaurant_id,
                    Order.placed_at >= min((g.created_at for g in groups), default=order.placed_at),
                )
                .order_by(Order.placed_at, Order.id)
            )
        ).all()
        group = next((g for g in groups if order_for_group(g, orders) is order), None)
        return split_order(order, group)

    async def require_user(self) -> uuid.UUID:
        return (await self._user()).id

    async def agent_profile(self) -> AgentProfile:
        user = await self._user()
        return AgentProfile(
            name=user.name,
            diet=Diet(user.diet),
            allergens=list(user.allergens),
            city=self._canonical_city(user.city),
            address=user.address,
            budget=None if user.budget is None else presenters.money(user.budget),
            lat=user.lat,
            lng=user.lng,
        )

    async def top_past_dishes(self, limit: int = 3) -> list[str]:
        user = await self._user()
        counts: Counter[str] = Counter()
        for order in await self._past_orders(user):
            for item in order.items:
                counts[str(item["name"])] += int(item["quantity"])
        return [name for name, _ in counts.most_common(limit)]

    @staticmethod
    def _session_out(chat: ChatSession) -> ChatSessionOut:
        return ChatSessionOut(
            id=chat.id, title=chat.title, created_at=chat.created_at, updated_at=chat.updated_at
        )

    async def _owned_chat(self, session_id: uuid.UUID) -> ChatSession:
        chat = await self.session.scalar(
            select(ChatSession).where(
                ChatSession.id == session_id, ChatSession.user_id == current_user_id()
            )
        )
        if chat is None:
            raise NotFound("Chat session not found.")
        return chat

    async def open_chat_session(self, session_id: uuid.UUID | None, title: str) -> ChatSessionOut:
        user = await self._user()
        if session_id is not None:
            return self._session_out(await self._owned_chat(session_id))
        chat = ChatSession(user_id=user.id, title=title[:120])
        self.session.add(chat)
        await self.session.commit()
        return self._session_out(chat)

    async def chat_history(self, session_id: uuid.UUID, limit: int) -> list[ChatHistoryItem]:
        chat = await self._owned_chat(session_id)
        if limit == 0:
            return []
        owned = (ChatMessage.session_id == chat.id) & (ChatMessage.user_id == chat.user_id)
        spoken = (
            select(ChatMessage.created_at)
            .where(owned, ChatMessage.role != ChatRole.TOOL.value)
            .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
            .limit(limit)
            .subquery()
        )
        rows = (
            await self.session.scalars(
                select(ChatMessage)
                .where(
                    owned,
                    ChatMessage.created_at
                    >= select(func.min(spoken.c.created_at)).scalar_subquery(),
                )
                .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
            )
        ).all()
        return [
            ChatHistoryItem(
                role=ChatRole(row.role),
                content=row.content,
                tool_calls=row.tool_calls,
                meta=row.meta,
            )
            for row in reversed(rows)
        ]

    async def append_chat_messages(
        self, session_id: uuid.UUID, items: Sequence[ChatHistoryItem]
    ) -> None:
        chat = await self._owned_chat(session_id)
        now = self._now()
        for offset, item in enumerate(items):
            self.session.add(
                ChatMessage(
                    session_id=chat.id,
                    user_id=chat.user_id,
                    role=item.role.value,
                    content=item.content,
                    tool_calls=item.tool_calls,
                    meta=item.meta,
                    created_at=now + timedelta(microseconds=offset),
                )
            )
        chat.updated_at = now
        await self.session.commit()

    async def list_chat_sessions(self, limit: int = 20) -> ChatSessionList:
        user = await self._user()
        rows = await self.session.scalars(
            select(ChatSession)
            .where(ChatSession.user_id == user.id)
            .order_by(ChatSession.updated_at.desc())
            .limit(limit)
        )
        return ChatSessionList(sessions=[self._session_out(row) for row in rows])

    async def chat_messages(self, session_id: uuid.UUID) -> ChatMessageList:
        chat = await self._owned_chat(session_id)
        rows = await self.session.scalars(
            select(ChatMessage)
            .where(
                ChatMessage.session_id == chat.id,
                ChatMessage.role.in_([ChatRole.USER.value, ChatRole.ASSISTANT.value]),
            )
            .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
            .limit(self.settings.chat_messages_max)
        )
        return ChatMessageList(
            session_id=chat.id,
            messages=[
                ChatMessageOut(
                    id=row.id,
                    role=ChatRole(row.role),
                    content=row.content,
                    created_at=row.created_at,
                )
                for row in reversed(rows.all())
            ],
        )

    async def ready(self) -> ReadyOut:
        await self.session.execute(text("SELECT 1"))
        return ReadyOut(status="ok", database="ok")
