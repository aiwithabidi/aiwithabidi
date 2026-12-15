import { writeFileSync } from 'node:fs';

for (const theme of ['light', 'dark']) {
  const dark = theme === 'dark';
  const ink = dark ? '#FDFAF7' : '#1D1C1B';
  const paper = dark ? '#1D1C1B' : '#FDFAF7';
  const accent = dark ? '#F9D863' : '#80382E';
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="610" height="316" viewBox="0 0 610 316" role="img" aria-labelledby="title desc">
  <title id="title">Mohammad-Ali Abidi · AgxntSix</title>
  <desc id="desc">AI systems that grow revenue, cut costs and give your team time back. 100+ projects delivered. A peptides company grew from $0 to $350K in three months. Clients save up to 100 hours a week.</desc>
  <rect width="610" height="316" rx="10" fill="${paper}"/>
  <g font-family="Arial, Helvetica, sans-serif" fill="${ink}">
    <circle cx="31" cy="30" r="9" fill="#80382E"/><path d="M31 21a9 9 0 0 1 9 9h-9Z" fill="#F9D863"/>
    <text x="49" y="36" font-size="17" letter-spacing="1">AGXNTSIX</text>
    <text x="586" y="36" font-size="17" text-anchor="end">Mohammad-Ali Abidi · Founder</text>
    <g font-family="Georgia, serif" font-size="40" letter-spacing="-1" fill="${ink}">
      <text x="23" y="96">AI systems that grow revenue,</text>
      <text x="23" y="142">cut costs and give your team</text>
      <text x="23" y="188">its time back.</text>
    </g>
    <path d="M24 211H586 M163 233V294 M383 233V294" stroke="${ink}" opacity=".25"/>
    <g font-family="Georgia, serif" font-size="32" fill="${accent}">
      <text x="24" y="253">100+</text><text x="180" y="253">$0 → $350K</text><text x="400" y="253">Up to 100 h</text>
    </g>
    <g font-size="18">
      <text x="24" y="280">projects</text><text x="24" y="301">delivered</text>
      <text x="180" y="280">revenue in 3 months</text><text x="180" y="301">for a peptides company</text>
      <text x="400" y="280">saved per week</text><text x="400" y="301">for one client</text>
    </g>
  </g>
</svg>\n`;
  writeFileSync(new URL(`../../assets/header-${theme}.svg`, import.meta.url), svg);
}
