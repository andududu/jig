// The page's own small signs. Drawn on 16 by 16, in the colour of the text around them.
const SHAPES = {
  sun: '<circle cx="8" cy="8" r="2.9"/><path d="M8 1.4v1.7M8 12.9v1.7M1.4 8h1.7M12.9 8h1.7M3.3 3.3l1.2 1.2M11.5 11.5l1.2 1.2M12.7 3.3l-1.2 1.2M4.5 11.5l-1.2 1.2"/>',
  moon: '<path d="M13.4 9.7A5.8 5.8 0 0 1 6.3 2.6a5.8 5.8 0 1 0 7.1 7.1Z"/>',
  info: '<circle cx="8" cy="8" r="6.2"/><path d="M8 7.4v3.6M8 4.9v.2"/>',
  vary: '<path d="M2 3.4v9.2M14 3.4v9.2M4.6 8h6.8M6.5 6.1 4.6 8l1.9 1.9M9.5 6.1 11.4 8l-1.9 1.9"/>',
  one: '<path d="M2 8h3.6M10.4 8H14"/><circle cx="8" cy="8" r="2.4"/>',
  computer: '<rect x="1.8" y="2.6" width="12.4" height="8.4" rx="1.2"/><path d="M5.4 13.6h5.2M8 11v2.6"/>',
  plus: '<path d="M8 2.8v10.4M2.8 8h10.4"/>',
  minus: '<path d="M2.8 8h10.4"/>',
  close: '<path d="m3.8 3.8 8.4 8.4M12.2 3.8l-8.4 8.4"/>',
  back: '<path d="M7 3.2 2.4 8 7 12.8M2.8 8h10.8"/>',
  down: '<path d="M8 2v8M4.8 7 8 10.2 11.2 7M2.5 13.5h11"/>',
  more: '<path d="m4 6 4 4 4-4"/>',
};
export function icon(name, size = 16) {
  const s = document.createElement("span"); s.className = "icon"; s.ariaHidden = "true";
  s.innerHTML = `<svg width="${size}" height="${size}" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">${SHAPES[name]}</svg>`;
  return s;
}
