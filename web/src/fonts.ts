// Fonts chosen from the Google Fonts catalogue and shipped with the app
// (Fontsource packages, SIL Open Font License 1.1), so no font is fetched
// from a CDN at run time and the screen looks the same everywhere.
// - Hahmlet: titles, room names, the big numbers on the 3D wall
// - Noto Sans KR: body text, tables, buttons
// Korean is split into small files by character range; the browser fetches
// only the pieces a page uses. Licence texts: public/licenses/.
import '@fontsource-variable/hahmlet';
import '@fontsource-variable/noto-sans-kr';
