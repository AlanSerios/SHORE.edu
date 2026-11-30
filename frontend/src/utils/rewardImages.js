const REWARDS = new Set(['paper.jpg', 'load20.png', 'drinks.png', 'pen.png', 'snacks.png', '10_pesos.png']);

// Map only bundled artwork. Admin-supplied URLs keep their original source.
export function rewardImage(url, large = false) {
  const filename = String(url || '').replace(/^\//, '');

  if (!REWARDS.has(filename)) return { src: url };
  const name = filename.replace(/\.[^.]+$/, '');

  return {
    src: `/rewards/${name}-320.webp`,
    srcSet: [160, 320, 640].map(size => `/rewards/${name}-${size}.webp ${size}w`).join(', '),
    sizes: large ? '160px' : '(min-width: 640px) 112px, 80px',
    width: 320,
    height: 320,
  };
}
