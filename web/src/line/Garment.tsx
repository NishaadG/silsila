const SIZES = ['2', '4', '6', '8', '10', '12', '14', 'S', 'M', 'L', 'XL', 'XXL']

const DYES = [
  { main: '#e0a235', deep: '#b57c1c', light: '#f2c469' }, // mustard
  { main: '#efe4cb', deep: '#c9b98f', light: '#fffaf0' }, // undyed
  { main: '#7f9ba0', deep: '#5a767b', light: '#a9c1c4' }, // grey blue
  { main: '#d2704c', deep: '#a34f31', light: '#eb9a7b' }, // rust
  { main: '#93a35a', deep: '#6d7c3b', light: '#b8c684' }, // moss
]

const dye = (id: string) => DYES[([...id].reduce((sum, c) => (sum * 104 + c.charCodeAt(0)) % 9973, 0)) % DYES.length]

/** Smaller sizes are drawn smaller, so a chain visibly runs down from big to small. */
export const widthOf = (size: string | null, big: boolean) => (58 + (size ? SIZES.indexOf(size) : 8) * 5) * (big ? 1.4 : 1)

const BODY = 'M33 9 Q50 20 67 9 L81 15 L98 56 L84 62 L75 41 L75 91 L25 91 L25 41 L16 62 L2 56 L19 15 Z'

type Props = { kind: string; size: string | null; owner: string; big: boolean }

export function Garment({ kind, size, owner, big }: Props) {
  const { main, deep, light } = dye(owner)
  const id = `knit-${owner}-${kind}`
  const flat = kind === 'shawl' || kind === 'blanket'
  return (
    <svg viewBox="0 0 100 98" width={widthOf(size, big)} role="img" aria-label={`${kind}${size ? `, size ${size}` : ''}`}>
      <defs>
        {kind === 'jacket' ? (
          <pattern id={id} width="100" height="13" patternUnits="userSpaceOnUse">
            <rect width="100" height="13" fill={main} />
            <path d="M0 12.2 H100" stroke={deep} strokeWidth="1.6" />
            <path d="M0 2 H100" stroke={light} strokeWidth="1" opacity=".7" />
          </pattern>
        ) : (
          <pattern id={id} width="7" height="6" patternUnits="userSpaceOnUse">
            <rect width="7" height="6" fill={deep} />
            <path d="M.4 -1 L3.5 3 L6.6 -1 M.4 5 L3.5 9 L6.6 5" stroke={main} strokeWidth="3.1" fill="none" strokeLinecap="round" />
          </pattern>
        )}
      </defs>
      {flat ? (
        <>
          <path d="M6 8 Q50 16 94 8 L92 84 Q50 91 8 84 Z" fill={`url(#${id})`} stroke={deep} strokeWidth="1.5" />
          <path d="M7 64 Q50 71 93 64 M7 72 Q50 79 93 72" stroke={light} strokeWidth="4" fill="none" />
          <path d="M12 85 v9 M24 87 v9 M37 88 v9 M50 88 v9 M63 88 v9 M76 87 v9 M88 85 v9" stroke={main} strokeWidth="2.4" strokeLinecap="round" />
        </>
      ) : (
        <>
          <path d={BODY} fill={`url(#${id})`} stroke={deep} strokeWidth="1.8" strokeLinejoin="round" />
          <path d="M33 9 Q50 20 67 9 L64 5 Q50 13 36 5 Z" fill={deep} />
          <path d="M25 84 H75 V92 H25 Z" fill={deep} />
          <path d="M2 56 L16 62 L18 56 L4.6 50 Z M98 56 L84 62 L82 56 L95.4 50 Z" fill={deep} />
          {kind === 'jacket' && (
            <path d="M50 14 V92" stroke={light} strokeWidth="2" strokeDasharray="1.6 1.6" />
          )}
        </>
      )}
      <path d="M22 1 h5 v15 h-5 z M73 1 h5 v15 h-5 z" fill="#cfa873" stroke="#7d5a33" strokeWidth="1" />
      {size && (
        <g>
          <rect x={size.length > 1 ? 33 : 37} y="46" width={size.length > 1 ? 34 : 26} height="25" rx="2" fill="#fbf6ea" stroke={deep} strokeDasharray="2.5 2" />
          <text x="50" y="64.5" textAnchor="middle" fontSize="18" fontWeight="700" fill="#2b1d16" fontFamily="Mukta, sans-serif">
            {size}
          </text>
        </g>
      )}
    </svg>
  )
}
