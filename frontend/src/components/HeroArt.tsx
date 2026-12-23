function Thali() {
  return (
    <svg
      viewBox="0 0 320 320"
      className="absolute -left-24 top-[392px] h-80 w-80 lg:top-10 lg:-left-32 xl:-left-16 2xl:left-4"
      focusable="false"
    >
      <circle cx="160" cy="160" r="156" fill="#d94300" />
      <circle cx="160" cy="154" r="150" fill="#fff" />
      <circle cx="160" cy="154" r="134" fill="#f1f1f6" />
      <circle cx="104" cy="104" r="40" fill="#fff" />
      <circle cx="104" cy="104" r="32" fill="#f7a928" />
      <path d="M86 100q10-10 20 0t18 0" fill="none" stroke="#fff3d6" strokeWidth="5" strokeLinecap="round" />
      <circle cx="196" cy="86" r="40" fill="#fff" />
      <circle cx="196" cy="86" r="32" fill="#2f8f55" />
      <rect x="180" y="72" width="15" height="15" rx="3" fill="#fff8ea" />
      <rect x="198" y="84" width="15" height="15" rx="3" fill="#fff8ea" />
      <rect x="180" y="94" width="13" height="13" rx="3" fill="#fff8ea" />
      <circle cx="248" cy="158" r="34" fill="#fff" />
      <circle cx="248" cy="158" r="26" fill="#c9341c" />
      <path d="M238 154q10-9 20 2" fill="none" stroke="#ffb199" strokeWidth="5" strokeLinecap="round" />
      <circle cx="186" cy="218" r="54" fill="#e9b872" />
      <circle cx="178" cy="210" r="54" fill="#f6d49a" />
      <g fill="#d99a4e">
        <circle cx="156" cy="196" r="6" />
        <circle cx="192" cy="186" r="8" />
        <circle cx="204" cy="222" r="6" />
        <circle cx="168" cy="232" r="8" />
      </g>
      <ellipse cx="82" cy="190" rx="38" ry="34" fill="#fff" />
      <g stroke="#e2d9c4" strokeWidth="4" strokeLinecap="round">
        <path d="M62 182l10 4M80 172l8 6M94 190l10-4M74 200l10 4M90 208l8-6" />
      </g>
    </svg>
  )
}

function Bowl() {
  return (
    <svg
      viewBox="0 0 320 320"
      className="absolute -right-24 top-[392px] h-80 w-80 lg:top-16 lg:-right-32 xl:-right-14 2xl:right-6"
      focusable="false"
    >
      <circle cx="160" cy="160" r="150" fill="#d94300" />
      <circle cx="160" cy="154" r="144" fill="#282c3f" />
      <circle cx="160" cy="154" r="122" fill="#f8c24e" />
      <g stroke="#fff3d6" strokeWidth="7" strokeLinecap="round">
        <path d="M74 120l20 8M96 84l12 18M140 62l18 10M204 74l-10 18M236 116l-20 6M250 168l-22-4M224 214l-14-16M176 246l-6-20M122 238l10-18M78 204l18-10M66 160l22 2M170 104l20 8M112 148l8 20M206 156l-18 12" />
      </g>
      <g stroke="#e0852a" strokeWidth="7" strokeLinecap="round">
        <path d="M118 110l18-8M212 134l12-14M92 178l16 8M148 200l18-6M194 206l12 14" />
      </g>
      <ellipse cx="146" cy="142" rx="34" ry="25" fill="#a8431c" />
      <ellipse cx="196" cy="180" rx="28" ry="21" fill="#8f3614" />
      <path d="M132 136q12-9 24-2M184 175q10-7 20-1" fill="none" stroke="#e08a54" strokeWidth="5" strokeLinecap="round" />
      <path d="M176 130c-2-26 14-38 34-40 2 22-10 38-34 40z" fill="#2f8f55" />
      <path d="M172 134c-20-8-24-24-18-42 18 6 26 22 18 42z" fill="#48b072" />
      <circle cx="112" cy="196" r="19" fill="#fff" />
      <circle cx="112" cy="196" r="12" fill="none" stroke="#d98bb0" strokeWidth="4" />
    </svg>
  )
}

export function HeroArt() {
  return (
    <div aria-hidden="true" className="pointer-events-none absolute inset-0 hidden overflow-hidden md:block">
      <Thali />
      <Bowl />
    </div>
  )
}
