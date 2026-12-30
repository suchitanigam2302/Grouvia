/* Soft "clay" drawings. They are decoration only, so screen readers skip them. */

const art = { 'aria-hidden': true, focusable: false, xmlns: 'http://www.w3.org/2000/svg' }

function Ball({ id, light, base, dark }) {
  return (
    <radialGradient id={id} cx="0.36" cy="0.26" r="0.85">
      <stop offset="0" stopColor={light} />
      <stop offset="0.5" stopColor={base} />
      <stop offset="1" stopColor={dark} />
    </radialGradient>
  )
}

/** The travel agent. She leans on whatever is placed directly below her. */
export function Mascot({ className = '' }) {
  return (
    <svg {...art} className={`mascot ${className}`} viewBox="0 0 320 236">
      <defs>
        <Ball id="m-hair" light="#93654c" base="#6d4433" dark="#472a20" />
        <Ball id="m-skin" light="#ffe3cf" base="#fbc9ab" dark="#e79f80" />
        <Ball id="m-hoodie" light="#c5b1f7" base="#a288e6" dark="#7458bd" />
        <Ball id="m-band" light="#ffe39a" base="#f8c14f" dark="#d9962a" />
        <Ball id="m-lens" light="#ff9fb0" base="#ee7189" dark="#c44c68" />
        <filter id="m-soft" x="-50%" y="-50%" width="200%" height="200%">
          <feGaussianBlur stdDeviation="5" />
        </filter>
        <filter id="m-blur" x="-50%" y="-50%" width="200%" height="200%">
          <feGaussianBlur stdDeviation="2.2" />
        </filter>
        <clipPath id="m-face">
          <path d="M105 106c0-38 24-60 56-60s57 22 57 60c0 40-25 64-57 64s-56-24-56-64z" />
        </clipPath>
      </defs>

      {/* bun and the hair behind the face */}
      <circle cx="146" cy="25" r="22" fill="url(#m-hair)" />
      <path
        d="M132 27c2-11 13-17 23-12M139 37c9 3 19-1 21-11"
        fill="none"
        stroke="#472a20"
        strokeOpacity="0.45"
        strokeWidth="2.5"
        strokeLinecap="round"
      />
      <rect x="130" y="39" width="35" height="11" rx="5.5" fill="url(#m-band)" />
      <path
        d="M90 112c-6-46 26-72 70-72 46 0 78 28 73 76-2 22-10 38-17 48-10 12-98 14-110-2-8-12-14-32-16-50z"
        fill="url(#m-hair)"
      />

      {/* hoodie */}
      <path d="M80 205c4-28 28-43 82-43s78 15 82 43z" fill="url(#m-hoodie)" />
      <path d="M112 172c18 24 82 24 100 0 8 9 2 27-50 27s-58-18-50-27z" fill="#8468cf" />
      <path
        d="M144 186v9M180 186v9"
        stroke="#efe7ff"
        strokeWidth="4"
        strokeLinecap="round"
        fill="none"
      />

      {/* face */}
      <path d="M144 158h36v18c0 14-36 14-36 0z" fill="#e8a585" />
      <circle cx="104" cy="116" r="12" fill="url(#m-skin)" />
      <circle cx="104" cy="131" r="3.5" fill="#f8c14f" />
      <path
        d="M105 106c0-38 24-60 56-60s57 22 57 60c0 40-25 64-57 64s-56-24-56-64z"
        fill="url(#m-skin)"
      />
      <g clipPath="url(#m-face)">
        <ellipse
          cx="124"
          cy="133"
          rx="14"
          ry="10"
          fill="#f7848a"
          opacity="0.6"
          filter="url(#m-soft)"
        />
        <ellipse
          cx="201"
          cy="133"
          rx="14"
          ry="10"
          fill="#f7848a"
          opacity="0.6"
          filter="url(#m-soft)"
        />
        <path
          d="M100 92c18 10 60 4 76-26 10 20 28 28 48 30V40H98z"
          fill="#a85f45"
          opacity="0.45"
          filter="url(#m-soft)"
        />
      </g>

      {/* wink, open eye, nose, smile */}
      <path
        d="M121 116c5-8 17-8 22 1"
        fill="none"
        stroke="#3a231c"
        strokeWidth="4.5"
        strokeLinecap="round"
      />
      <path d="M122 114l-6-3M125 110l-4-5" stroke="#3a231c" strokeWidth="3" strokeLinecap="round" />
      <ellipse cx="189" cy="115" rx="11" ry="13.5" fill="#fff" />
      <ellipse cx="188" cy="116" rx="9" ry="11.5" fill="#4b2c21" />
      <ellipse cx="188" cy="118" rx="5.5" ry="7" fill="#24130e" />
      <circle cx="191.5" cy="111" r="3.6" fill="#fff" />
      <circle cx="184.5" cy="121" r="1.7" fill="#fff" />
      <path
        d="M177 108c4-8 18-9 23 0l4-4M200 107l5-1"
        fill="none"
        stroke="#3a231c"
        strokeWidth="3.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M118 97c6-5 15-6 22-2M178 91c7-5 17-4 23 2"
        fill="none"
        stroke="#5a372a"
        strokeWidth="5"
        strokeLinecap="round"
      />
      <ellipse cx="160" cy="129" rx="5.5" ry="4" fill="#ee9c80" />
      <ellipse cx="158.5" cy="127.5" rx="2" ry="1.3" fill="#ffe3d3" />
      <path d="M143 139c10 4 25 4 35-1 1 13-7 21-17 21s-18-8-18-20z" fill="#7c2636" />
      <path d="M146 140.500c9 3 20 3 29-.5l-1 4c-9 3-18 3-27 0z" fill="#fff" />
      <path d="M150 154c5-6 16-6 21-1-6 7-15 8-21 1z" fill="#f27c86" />

      {/* fringe */}
      <path
        d="M93 118c-6-40 14-72 62-75 18-1 26 6 25 14-8 28-44 40-66 42-10 2-13 14-13 26-4 4-7-1-8-7z"
        fill="url(#m-hair)"
      />
      <path
        d="M170 48c30-6 58 18 59 54 0 16-3 28-8 38-4-2-3-10-3-18-1-14-7-22-18-27-16-7-30-24-30-47z"
        fill="url(#m-hair)"
      />
      <path
        d="M106 88c12-22 30-32 54-35M114 94c18-6 36-16 48-32M186 56c18 8 28 20 32 38"
        fill="none"
        stroke="#b98363"
        strokeOpacity="0.5"
        strokeWidth="3"
        strokeLinecap="round"
      />
      <path
        d="M96 118c-3 18 0 32 8 42M226 124c1 14-2 24-8 34"
        fill="none"
        stroke="#5b382a"
        strokeWidth="6"
        strokeLinecap="round"
      />

      {/* sunglasses pushed up into the hair */}
      <g transform="rotate(-5 160 62)">
        <path d="M150 60c6-5 14-5 20 0" fill="none" stroke="#fff3ee" strokeWidth="5" />
        <rect
          x="112"
          y="50"
          width="42"
          height="27"
          rx="13"
          fill="url(#m-lens)"
          stroke="#fff3ee"
          strokeWidth="4.500"
        />
        <rect
          x="166"
          y="50"
          width="42"
          height="27"
          rx="13"
          fill="url(#m-lens)"
          stroke="#fff3ee"
          strokeWidth="4.500"
        />
        <path
          d="M121 62c2-4 6-6 11-6M175 62c2-4 6-6 11-6"
          fill="none"
          stroke="#fff"
          strokeOpacity="0.75"
          strokeWidth="3.500"
          strokeLinecap="round"
        />
      </g>

      {/* raised hand with its sleeve */}
      <path
        d="M205 143c6-9 17-9 23 0 6 8 5 21-2 28-7 6-19 6-24-2-4-8-3-18 3-26z"
        fill="url(#m-skin)"
      />
      <path
        d="M210 150c2-5 6-7 10-6M208 157c3-5 7-6 11-5"
        fill="none"
        stroke="#dc9474"
        strokeWidth="2.200"
        strokeLinecap="round"
      />
      <path
        d="M202 165c10-7 28-6 35 3 14 9 27 22 30 37 2 14-9 21-28 21-22 0-42-2-46-13-3-12 1-36 9-48z"
        fill="url(#m-hoodie)"
      />
      <path
        d="M203 168c11 6 24 7 34 2"
        fill="none"
        stroke="#7458bd"
        strokeOpacity="0.6"
        strokeWidth="4"
        strokeLinecap="round"
      />

      {/* folded arm */}
      <ellipse
        cx="118"
        cy="226"
        rx="70"
        ry="7"
        fill="#6f55b0"
        opacity="0.3"
        filter="url(#m-blur)"
      />
      <path d="M150 196c12-5 28-4 36 3 6 6 5 15-2 20-9 6-26 6-36 1z" fill="url(#m-skin)" />
      <path
        d="M170 202c6 0 10 2 13 5M168 210c6-1 10 0 13 2"
        fill="none"
        stroke="#dc9474"
        strokeWidth="2.200"
        strokeLinecap="round"
      />
      <path
        d="M53 206c-2-18 14-33 38-34 26 0 48 9 64 19 7 8 6 25-1 32-24 7-54 6-78 3-14-2-22-9-23-20z"
        fill="url(#m-hoodie)"
      />
      <path
        d="M150 192c5 9 5 21 0 30"
        fill="none"
        stroke="#7458bd"
        strokeOpacity="0.6"
        strokeWidth="4"
        strokeLinecap="round"
      />
      <path
        d="M68 194c8-9 22-12 36-9"
        fill="none"
        stroke="#fff"
        strokeOpacity="0.35"
        strokeWidth="6"
        strokeLinecap="round"
        filter="url(#m-blur)"
      />
    </svg>
  )
}

export function Cloud({ className = '' }) {
  return (
    <svg {...art} className={`cloud ${className}`} viewBox="0 0 120 72">
      <defs>
        <linearGradient id="cloud" x1="0" y1="0" x2="0.2" y2="1">
          <stop offset="0" stopColor="#fffdfc" />
          <stop offset="0.55" stopColor="#f6edf4" />
          <stop offset="1" stopColor="#d3c2ea" />
        </linearGradient>
      </defs>
      <path
        d="M24 66C8 66 2 56 4 46s12-16 22-13C28 15 42 5 58 6s26 11 29 23c14-3 28 5 28 19s-9 18-22 18z"
        fill="url(#cloud)"
      />
      <path
        d="M36 27c4-8 11-12 19-12"
        fill="none"
        stroke="#fff"
        strokeWidth="6"
        strokeLinecap="round"
      />
    </svg>
  )
}

export function Plane({ className = '' }) {
  return (
    <svg {...art} className={`plane ${className}`} viewBox="0 0 150 100">
      <defs>
        <linearGradient id="plane-body" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#fffdfc" />
          <stop offset="0.6" stopColor="#f5eaf0" />
          <stop offset="1" stopColor="#cdb9e6" />
        </linearGradient>
        <Ball id="plane-wing" light="#ffb9c3" base="#f28fa0" dark="#cd637b" />
      </defs>
      <g transform="rotate(-12 75 50)">
        <path d="M70 40L54 14c-2-5 6-7 11-3l28 27z" fill="url(#plane-wing)" />
        <path d="M22 44L10 20c-1-5 9-6 13-2l18 22z" fill="url(#plane-wing)" />
        <path
          d="M16 46c-2-8 6-12 16-11l70 1c22 1 38 8 38 18s-16 18-38 18H60C36 72 19 62 16 46z"
          fill="url(#plane-body)"
        />
        <path d="M112 42c9 1 16 4 20 9h-17c-5 0-7-8-3-9z" fill="#7f62cc" />
        <g fill="#9c82e2">
          <circle cx="58" cy="50" r="4.500" />
          <circle cx="75" cy="50" r="4.500" />
          <circle cx="92" cy="50" r="4.500" />
        </g>
        <path d="M66 58h30L64 88c-5 4-14 3-12-3z" fill="url(#plane-wing)" />
      </g>
    </svg>
  )
}

function Pot({ id, light, base, dark }) {
  return (
    <>
      <defs>
        <linearGradient id={id} x1="0" x2="1">
          <stop offset="0" stopColor={light} />
          <stop offset="0.55" stopColor={base} />
          <stop offset="1" stopColor={dark} />
        </linearGradient>
      </defs>
      <path d="M36 214h78l-8 62c-1 9-7 14-15 14H59c-8 0-14-5-15-14z" fill={`url(#${id})`} />
      <rect x="28" y="200" width="94" height="24" rx="12" fill={`url(#${id})`} />
      <path d="M40 224h70l-1 6H41z" fill="#4a2b50" opacity="0.16" />
    </>
  )
}

const LEAVES = [
  [75, 150, -62],
  [75, 150, 62],
  [75, 108, -52],
  [75, 108, 52],
  [75, 70, -34],
  [75, 70, 34],
  [75, 50, 0],
]

export function Plant({ className = '' }) {
  return (
    <svg {...art} className={`plant ${className}`} viewBox="-10 -10 170 304">
      <defs>
        <linearGradient id="leaf" x1="0" x2="1">
          <stop offset="0" stopColor="#a5cb7c" />
          <stop offset="0.48" stopColor="#7fae5e" />
          <stop offset="0.52" stopColor="#6d9c51" />
          <stop offset="1" stopColor="#4f7d3e" />
        </linearGradient>
      </defs>
      <path d="M75 206V44" stroke="#5f8b45" strokeWidth="7" strokeLinecap="round" />
      {LEAVES.map(([x, y, turn]) => (
        <path
          key={`${y}${turn}`}
          d="M0 0c-26-16-28-46 0-68 28 22 26 52 0 68z"
          transform={`translate(${x} ${y + 14}) rotate(${turn})`}
          fill="url(#leaf)"
        />
      ))}
      <Pot id="pot-sand" light="#fbd9bd" base="#eebb95" dark="#cf9168" />
    </svg>
  )
}

export function Flower({ className = '' }) {
  return (
    <svg {...art} className={`flower ${className}`} viewBox="0 60 150 234">
      <defs>
        <Ball id="petal" light="#ffd0d3" base="#f7a3ad" dark="#db7489" />
        <Ball id="middle" light="#ffe9a3" base="#f9c852" dark="#de9b2c" />
        <Ball id="leaf-round" light="#a5cb7c" base="#76a657" dark="#4f7d3e" />
      </defs>
      <path d="M75 206v-70" stroke="#5f8b45" strokeWidth="7" strokeLinecap="round" />
      <path d="M75 200c-30 2-44-12-46-30 26-2 44 8 46 30z" fill="url(#leaf-round)" />
      <path d="M75 200c30 2 44-12 46-30-26-2-44 8-46 30z" fill="url(#leaf-round)" />
      {[0, 72, 144, 216, 288].map((turn) => (
        <ellipse
          key={turn}
          cx="75"
          cy="88"
          rx="17"
          ry="20"
          transform={`rotate(${turn} 75 110)`}
          fill="url(#petal)"
        />
      ))}
      <circle cx="75" cy="110" r="14" fill="url(#middle)" />
      <Pot id="pot-pink" light="#fbb9b4" base="#ec9292" dark="#c86a78" />
    </svg>
  )
}

export function Suitcase({ className = '' }) {
  return (
    <svg {...art} className={`suitcase ${className}`} viewBox="0 0 130 150">
      <defs>
        <Ball id="case" light="#c8b5f8" base="#a288e6" dark="#7055b8" />
      </defs>
      <path
        d="M46 40V16c0-5 3-8 8-8h22c5 0 8 3 8 8v24"
        fill="none"
        stroke="#f8c14f"
        strokeWidth="8"
      />
      <circle cx="34" cy="140" r="8" fill="#5a4390" />
      <circle cx="96" cy="140" r="8" fill="#5a4390" />
      <rect x="10" y="34" width="110" height="104" rx="22" fill="url(#case)" />
      <path d="M40 40v92M90 40v92" stroke="#7a5fc4" strokeWidth="6" strokeLinecap="round" />
      <circle cx="65" cy="78" r="15" fill="#fff6f1" />
      <path d="M65 87c-9-6-10-10-9-13 2-4 7-4 9 0 2-4 7-4 9 0 1 3 0 7-9 13z" fill="#ee7189" />
      <path
        d="M24 60c1-8 6-13 14-14"
        fill="none"
        stroke="#fff"
        strokeOpacity="0.6"
        strokeWidth="6"
        strokeLinecap="round"
      />
    </svg>
  )
}

export function Heart({ className = '' }) {
  return (
    <svg {...art} className={`heart ${className}`} viewBox="0 0 40 36">
      <defs>
        <Ball id="heart" light="#ffb3ba" base="#f27f8d" dark="#cf5570" />
      </defs>
      <path
        d="M20 34C6 25 1 17 3 10 5 2 15 0 20 9 25 0 35 2 37 10c2 7-3 15-17 24z"
        fill="url(#heart)"
      />
    </svg>
  )
}

/** What stands around every page. Hidden on small screens, where there is no room for it. */
export function Scenery() {
  return (
    <div className="scenery" aria-hidden="true">
      <span className="hill left" />
      <span className="hill right" />
      <Cloud className="one" />
      <Cloud className="two" />
      <Plane />
      <Plant />
      <Flower />
    </div>
  )
}
