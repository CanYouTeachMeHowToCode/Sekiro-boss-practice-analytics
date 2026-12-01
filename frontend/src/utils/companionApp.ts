/** Whether the page is open inside the companion app's window (0.2.0 and later), which adds
 * "SekiroCompanion/<version>" to the user agent. There the app connects with the page's login by itself, so the page
 * offers no download or connection code. */
export function inCompanionApp(userAgent: string = navigator.userAgent): boolean {
  return /\bSekiroCompanion\/\d/.test(userAgent);
}
