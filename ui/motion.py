"""Animation for the interface: entrances, hovers, charts and counting numbers.

The CSS only moves things that are already on the page, and the entrance
animations use `backwards` fill so nothing keeps a transform once it has
landed. All of it is switched off when the system asks for reduced motion.

Streamlit keeps elements in place across reruns, so entrances play when
something first appears, not on every widget click.
"""
import streamlit as st

CSS = """
<style>
/* The count-up script's holder shows nothing, so it takes no space. */
[data-testid="stElementContainer"]:has(> [data-testid="stHtml"] > script) { display: none; }

@media (prefers-reduced-motion: no-preference) {

  @keyframes pfi-rise { from { opacity: 0; transform: translateY(22px) scale(.97); } }
  @keyframes pfi-drop { from { opacity: 0; transform: translateY(-18px); } }
  @keyframes pfi-slide { from { opacity: 0; transform: translateX(-22px); } }
  @keyframes pfi-fade { from { opacity: 0; } }
  @keyframes pfi-pop {
      0% { opacity: 0; transform: scale(.3) rotate(-18deg); }
      70% { opacity: 1; transform: scale(1.12) rotate(4deg); }
  }
  @keyframes pfi-flow { 50% { background-position: 100% 50%; } }
  @keyframes pfi-bob { 50% { transform: translateY(-5px) rotate(4deg); } }
  @keyframes pfi-drift { 50% { transform: translate(-34px, 22px) scale(1.14); } }
  @keyframes pfi-drift-back { 50% { transform: translate(46px, -18px) scale(.82); } }
  @keyframes pfi-shine { 0% { left: -40%; } 35%, 100% { left: 130%; } }
  @keyframes pfi-wipe {
      from { clip-path: inset(0 100% 0 0); }
      to   { clip-path: inset(0 0 0 0); }
  }
  @keyframes pfi-spin-in { from { opacity: 0; transform: rotate(-110deg) scale(.55); } }
  @keyframes pfi-grow { from { clip-path: inset(0 100% 0 0 round 8px); } }
  @keyframes pfi-glow {
      50% { box-shadow: 0 0 18px color-mix(in srgb, var(--accent-a) 45%, transparent); }
  }
  @keyframes pfi-nudge { 50% { transform: translateX(5px); } }
  @keyframes pfi-wiggle { 30% { transform: rotate(-14deg) scale(1.15); }
                          65% { transform: rotate(10deg) scale(1.1); } }

  /* Soft colour clouds drifting behind the page */
  [data-testid="stApp"]::before, [data-testid="stApp"]::after {
      content: ""; position: fixed; width: 46vw; height: 46vw; border-radius: 50%;
      pointer-events: none; z-index: 0;
      background: radial-gradient(circle,
          color-mix(in srgb, var(--accent-a) 13%, transparent), transparent 68%);
      animation: pfi-drift 18s ease-in-out infinite;
  }
  [data-testid="stApp"]::before { top: -12vw; right: -10vw; }
  [data-testid="stApp"]::after {
      bottom: -18vw; left: 18vw; animation-name: pfi-drift-back; animation-duration: 23s;
      background: radial-gradient(circle,
          color-mix(in srgb, var(--accent-b) 11%, transparent), transparent 68%);
  }

  /* Banner */
  .hero {
      background-size: 220% 220%;
      background-image: linear-gradient(120deg,
          var(--accent-a), var(--accent-b), var(--accent-a));
      animation: pfi-drop .6s cubic-bezier(.2,.8,.3,1) backwards,
                 pfi-flow 9s ease-in-out infinite;
  }
  .hero::before { animation: pfi-drift 8s ease-in-out infinite; }
  .hero::after  { animation: pfi-drift-back 6s ease-in-out infinite; }
  .hero-icon {
      animation: pfi-pop .7s .15s ease-out backwards,
                 pfi-bob 3.2s 1s ease-in-out infinite;
  }
  .hero-title { animation: pfi-slide .55s .2s ease-out backwards; }
  .hero-sub   { animation: pfi-slide .55s .32s ease-out backwards; }
  .hero > div:last-child::after {
      content: ""; position: absolute; top: 0; bottom: 0; left: -40%; width: 22%;
      transform: skewX(-20deg); pointer-events: none;
      background: linear-gradient(90deg, transparent, rgba(255,255,255,.25), transparent);
      animation: pfi-shine 6s .8s ease-in-out infinite;
  }

  .pfi-replay, .pfi-replay *, .pfi-replay *::before, .pfi-replay *::after,
  .pfi-replay::before, .pfi-replay::after { animation: none !important; }

  /* Cards and tiles rise in one after another */
  .kpi-card, [data-testid="stMetric"], [class*="st-key-card_"] {
      animation: pfi-rise .55s cubic-bezier(.2,.8,.3,1.2) backwards;
  }
  .kpi-card:nth-child(2) { animation-delay: .09s; }
  .kpi-card:nth-child(3) { animation-delay: .18s; }
  .kpi-card:nth-child(4) { animation-delay: .27s; }
  .kpi-card:nth-child(5) { animation-delay: .36s; }
  .kpi-card:nth-child(n+6) { animation-delay: .45s; }
  [data-testid="stColumn"]:nth-child(2) :is([data-testid="stMetric"], [class*="st-key-card_"]) { animation-delay: .1s; }
  [data-testid="stColumn"]:nth-child(3) [data-testid="stMetric"] { animation-delay: .2s; }
  [data-testid="stColumn"]:nth-child(n+4) [data-testid="stMetric"] { animation-delay: .3s; }

  /* Hover: lift, a sweep of light, and the icon wiggles */
  [data-testid="stMetric"], [class*="st-key-card_"] {
      transition: translate .2s, box-shadow .2s;
  }
  [data-testid="stMetric"]:hover, [class*="st-key-card_"]:hover {
      translate: 0 -4px;
      box-shadow: 0 10px 26px color-mix(in srgb, var(--accent-a) 24%, transparent);
  }
  .kpi-card { position: relative; overflow: hidden; }
  .kpi-card::after {
      content: ""; position: absolute; top: 0; bottom: 0; left: -60%; width: 40%;
      transform: skewX(-20deg); pointer-events: none;
      background: linear-gradient(90deg, transparent,
          color-mix(in srgb, var(--c) 30%, transparent), transparent);
      transition: left .55s ease;
  }
  .kpi-card:hover::after { left: 130%; }
  .card-icon { animation: pfi-pop .6s .35s ease-out backwards; }
  [class*="st-key-card_"]:hover .card-icon { animation: pfi-wiggle .6s ease; }

  /* Headings, badges, notes and dividers */
  .section-header, .section-header-week { animation: pfi-slide .5s ease-out backwards; }
  [data-testid="stHeading"] h3 { animation: pfi-slide .5s ease-out backwards; }
  .scope-badge { animation: pfi-pop .5s .3s ease-out backwards; }
  .muted-note { animation: pfi-fade .8s .2s backwards; }
  .fancy-divider { background-size: 200% 100%; animation: pfi-flow 4s ease-in-out infinite; }
  [data-testid="stAlert"] { animation: pfi-slide .5s .25s ease-out backwards; }

  /* Tables, charts and progress bars */
  [data-testid="stDataFrame"], [data-testid="stTable"] { animation: pfi-rise .6s ease-out backwards; }
  [data-testid="stPlotlyChart"] { animation: pfi-fade .5s ease-out backwards; }
  [data-testid="stPlotlyChart"] :is(.barlayer, .scatterlayer, .waterfalllayer) {
      animation: pfi-wipe 1.2s .15s cubic-bezier(.4,0,.2,1) backwards;
  }
  [data-testid="stPlotlyChart"] :is(.pielayer, .treemaplayer) {
      transform-box: fill-box; transform-origin: center;
      animation: pfi-spin-in .9s .1s cubic-bezier(.2,.8,.3,1) backwards;
  }
  [data-testid="stPlotlyChart"] .treemaplayer { animation-name: pfi-rise; }
  [data-testid="stPlotlyChart"] :is(.sankey, .indicatorlayer) { animation: pfi-fade 1.1s .2s backwards; }
  [data-testid="stProgress"] [role="progressbar"] { animation: pfi-grow 1.1s .3s ease-out backwards; }

  /* Sidebar */
  [data-testid="stSidebarNavLink"] { transition: translate .18s, background-color .18s; }
  [data-testid="stSidebarNavLink"]:hover { translate: 5px 0; }
  [data-testid="stSidebarNavLink"]:hover > span:first-child { animation: pfi-wiggle .6s ease; }
  [data-testid="stSidebarNavLink"][aria-current="page"] { animation: pfi-glow 3s ease-in-out infinite; }

  /* Buttons and page links */
  [data-testid^="stBaseButton-"] { transition: translate .15s, scale .1s, box-shadow .2s; }
  [data-testid^="stBaseButton-"]:not([data-testid*="header"]):hover:enabled {
      translate: 0 -2px;
      box-shadow: 0 6px 16px color-mix(in srgb, var(--accent-a) 32%, transparent);
  }
  [data-testid^="stBaseButton-"]:active:enabled { scale: .96; }
  [data-testid="stPageLink"] a:hover > span:first-child { animation: pfi-nudge .7s ease-in-out infinite; }
}
</style>
"""

# Figures count up to their value, and from the old value to the new one when
# filters change. Only the digits of an existing text node are touched, and the
# exact original text is always written back at the end (by a timer too, as
# animation frames stop in a background tab).
COUNT_UP = r"""
<script>
(() => {
  if (window.pfiCountUp) return;
  window.pfiCountUp = true;

  const TARGETS = '.kpi-value, [data-testid="stMetricValue"]';
  const NUMBER = /^(\D{0,6}?)(\d[\d,]*(?:\.\d+)?)(\s?%)?$/;
  const DURATION = 900;
  const state = new WeakMap();
  const still = window.matchMedia('(prefers-reduced-motion: reduce)');

  function textNode(el) {
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      if (/\d/.test(node.nodeValue)) return node;
    }
    return null;
  }

  function animate(el) {
    const node = textNode(el);
    if (!node) return;
    const previous = state.get(el);
    const text = node.nodeValue;
    if (previous && (text === previous.shown || text === previous.final)) return;

    const match = text.trim().match(NUMBER);
    if (!match) return;
    const [, prefix, digits, suffix = ''] = match;
    const target = Number(digits.replace(/,/g, ''));
    const decimals = (digits.split('.')[1] || '').length;
    const from = previous && previous.prefix === prefix ? previous.target : 0;
    const record = { final: text, shown: text, prefix, target };
    state.set(el, record);
    if (still.matches || document.hidden || from === target) return;

    const format = value => prefix + value.toLocaleString('en-US', {
      minimumFractionDigits: decimals, maximumFractionDigits: decimals,
      useGrouping: digits.includes(',') || target < 1000,
    }) + suffix;
    const current = () => state.get(el) === record && node.nodeValue === record.shown;
    const write = value => { record.shown = value; node.nodeValue = value; };
    const finish = () => { if (current()) write(record.final); };

    const start = performance.now();
    const step = now => {
      if (!current()) return;
      const progress = Math.min(Math.max((now - start) / DURATION, 0), 1);
      if (progress === 1) return finish();
      write(format(from + (target - from) * (1 - Math.pow(1 - progress, 3))));
      requestAnimationFrame(step);
    };
    write(format(from));
    requestAnimationFrame(step);
    setTimeout(finish, DURATION + 250);
  }

  // Streamlit reuses the banner between pages, so restart its animations when
  // the title changes.
  const titles = new WeakMap();
  function replayBanner(title) {
    const before = titles.get(title);
    titles.set(title, title.textContent);
    if (before === undefined || before === title.textContent) return;
    const banner = title.closest('.hero');
    if (!banner) return;
    banner.classList.add('pfi-replay');
    void banner.offsetWidth;  // apply "no animation" before taking it off again
    banner.classList.remove('pfi-replay');
  }

  const scan = () => {
    document.querySelectorAll('.hero-title').forEach(replayBanner);
    document.querySelectorAll(TARGETS).forEach(animate);
  };
  new MutationObserver(scan).observe(document.body,
    { childList: true, subtree: true, characterData: true });
  scan();
})();
</script>
"""


def apply_motion():
    """Start the count-up script. The CSS above is added with the theme's own."""
    st.html(COUNT_UP, unsafe_allow_javascript=True)
