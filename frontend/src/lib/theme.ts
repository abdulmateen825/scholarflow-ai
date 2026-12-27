/** Reads a theme colour for canvas drawings, which cannot use CSS variables. */
export const token = (name: string) => getComputedStyle(document.documentElement).getPropertyValue(`--${name}`).trim()
