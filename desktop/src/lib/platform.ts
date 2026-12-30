/** Operating-system checks for the few places where the UI must differ. */

/** `true` on macOS, in the desktop app as well as in a browser. */
export const isMac: boolean = navigator.userAgent.includes("Mac");
