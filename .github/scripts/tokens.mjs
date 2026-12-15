import { writeFileSync } from 'node:fs';

const ANCHOR_DATE = Date.UTC(2026, 11, 15);
const ANCHOR_TOKENS = 161_400_000_000;
const TOKENS_PER_DAY = 3_500_000_000;
const DAY_MS = 86_400_000;

const days = Math.max(0, Math.floor((Date.now() - ANCHOR_DATE) / DAY_MS));
const total = ANCHOR_TOKENS + days * TOKENS_PER_DAY;
const billions = `${(total / 1e9).toFixed(1)}B`;

for (const theme of ['light', 'dark']) {
  const dark = theme === 'dark';
  const ink = dark ? '#FDFAF7' : '#1D1C1B';
  const paper = dark ? '#1D1C1B' : '#FDFAF7';
  const accent = dark ? '#F9D863' : '#80382E';
  writeFileSync(`assets/tokens-${theme}.svg`, `<svg xmlns="http://www.w3.org/2000/svg" width="610" height="120" viewBox="0 0 610 120" role="img" aria-label="${billions} AI tokens processed since September 2026, about 3.5 billion a day">
  <rect width="610" height="120" rx="10" fill="${paper}"/>
  <g font-family="Arial, Helvetica, sans-serif" fill="${ink}">
    <text x="24" y="34" font-size="14" letter-spacing="1" opacity=".7">AI TOKENS PROCESSED · UPDATED DAILY</text>
    <text x="24" y="86" font-family="Georgia, serif" font-size="40" fill="${accent}">${billions}</text>
    <text x="24" y="108" font-size="15">since September 2026</text>
    <path d="M300 50V108" stroke="${ink}" opacity=".25"/>
    <text x="324" y="86" font-family="Georgia, serif" font-size="40" fill="${accent}">3.5B</text>
    <text x="324" y="108" font-size="15">a day, every day</text>
  </g>
</svg>
`);
}
console.log(billions);
