/**
 * Behaviour for the standalone 500 page.
 *
 * That page does not extend base.html and so does not load base.js, which
 * must not run here: it expects the site chrome. This file carries just
 * the two things the page needs: the js class on <html>, and "Go Back".
 */
(function () {
    'use strict';

    document.documentElement.classList.remove('no-js');
    document.documentElement.classList.add('js');

    var button = document.querySelector('[data-go-back]');
    if (!button) { return; }

    // Falls back to the homepage when there is no earlier entry, which is
    // the case for a visitor who landed straight on a broken link.
    button.addEventListener('click', function () {
        if (window.history.length > 1) {
            window.history.back();
        } else {
            window.location.href = '/';
        }
    });
}());
