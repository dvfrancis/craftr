/**
 * Swap no-js for js on <html> before the page first paints.
 *
 * Loaded, not deferred, in <head>. The mobile menu is hidden only under
 * .js, so if this waited for base.js at the end of <body> the open panel
 * would flash on screen first. Kept apart from base.js so it stays tiny
 * and blocks nothing else.
 */
document.documentElement.classList.remove('no-js');
document.documentElement.classList.add('js');
