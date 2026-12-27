let requested = false

/** Lets the toolbar ask the next new diagram to open with its code showing. */
export const requestOpen = () => { requested = true }
export const takeOpenRequest = () => { const open = requested; requested = false; return open }
