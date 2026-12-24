from typing import Any, ClassVar


class DomainError(Exception):
    code: ClassVar[str] = "DOMAIN_ERROR"
    status_code: ClassVar[int] = 400
    default_message: ClassVar[str] = "The request could not be processed."

    def __init__(self, message: str | None = None, *, details: dict[str, Any] | None = None):
        self.message = message or self.default_message
        self.details = details or {}
        super().__init__(self.message)

    def to_payload(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"ok": False, "code": self.code, "message": self.message}
        if self.details:
            payload["details"] = self.details
        return payload


class ValidationFailed(DomainError):
    code = "VALIDATION_ERROR"
    status_code = 400
    default_message = "The request is invalid."


class AuthenticationFailed(DomainError):
    code = "AUTHENTICATION_FAILED"
    status_code = 401
    default_message = "Invalid credentials."


class Forbidden(DomainError):
    code = "FORBIDDEN"
    status_code = 403
    default_message = "This action is not allowed."


class RateLimited(DomainError):
    code = "RATE_LIMITED"
    status_code = 429
    default_message = "Too many requests."


class NotFound(DomainError):
    code = "NOT_FOUND"
    status_code = 404
    default_message = "The requested resource was not found."


class EmailTaken(DomainError):
    code = "EMAIL_TAKEN"
    status_code = 409
    default_message = "An account with this email already exists."


class DietViolation(DomainError):
    code = "DIET_VIOLATION"
    status_code = 400
    default_message = "This dish does not match the dietary preference."


class AllergenViolation(DomainError):
    code = "ALLERGEN_VIOLATION"
    status_code = 400
    default_message = "This dish contains a restricted allergen."


class DishUnavailable(DomainError):
    code = "DISH_UNAVAILABLE"
    status_code = 409
    default_message = "This dish is currently unavailable."


class RestaurantClosed(DomainError):
    code = "RESTAURANT_CLOSED"
    status_code = 409
    default_message = "The restaurant is currently closed."


class RestaurantConflict(DomainError):
    code = "RESTAURANT_CONFLICT"
    status_code = 409
    default_message = (
        "The cart contains items from another restaurant. Pass replace_cart=true to replace them."
    )


class QuantityLimitExceeded(DomainError):
    code = "QUANTITY_LIMIT"
    status_code = 400
    default_message = "Quantity per dish must be between 1 and 20."


class CartEmpty(DomainError):
    code = "CART_EMPTY"
    status_code = 400
    default_message = "The cart is empty."


class ConfirmationNotFound(DomainError):
    code = "CONFIRMATION_NOT_FOUND"
    status_code = 404
    default_message = "Confirmation not found. Call preview_order first."


class ConfirmationExpired(DomainError):
    code = "CONFIRMATION_EXPIRED"
    status_code = 409
    default_message = "The confirmation has expired. Call preview_order again."


class ConfirmationUsed(DomainError):
    code = "CONFIRMATION_USED"
    status_code = 409
    default_message = "The confirmation has already been used."


class CartChanged(DomainError):
    code = "CART_CHANGED"
    status_code = 409
    default_message = "The cart changed after preview. Call preview_order again."


class HighValueAckRequired(DomainError):
    code = "HIGH_VALUE_ACK_REQUIRED"
    status_code = 400
    default_message = "Orders above the high-value threshold require confirm_high_value=true."


class OrderNotCancellable(DomainError):
    code = "ORDER_NOT_CANCELLABLE"
    status_code = 409
    default_message = "The order can no longer be cancelled."


class IdempotencyConflict(DomainError):
    code = "IDEMPOTENCY_CONFLICT"
    status_code = 409
    default_message = "The Idempotency-Key was already used for a different confirmation."


class GroupOrderClosed(DomainError):
    code = "GROUP_ORDER_CLOSED"
    status_code = 409
    default_message = "This group order is no longer accepting items."


class GroupOrderFull(DomainError):
    code = "GROUP_ORDER_FULL"
    status_code = 409
    default_message = "This group order has reached its item limit."


class ServiceUnavailable(DomainError):
    code = "SERVICE_UNAVAILABLE"
    status_code = 503
    default_message = "The service is temporarily unavailable. Please try again shortly."


class LLMUnavailable(DomainError):
    code = "LLM_UNAVAILABLE"
    status_code = 503
    default_message = "The assistant is temporarily unavailable."
