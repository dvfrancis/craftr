/**
 * Craftr site-wide behaviour: mobile navigation, message toasts, and
 * cookie consent with consent-gated Google Analytics.
 *
 * Google Analytics is never in the HTML. loadAnalytics() injects it only
 * once the visitor has granted consent (now or on an earlier visit).
 */
(function () {
    'use strict';

    document.documentElement.classList.remove('no-js');
    document.documentElement.classList.add('js');

    var CONSENT_COOKIE = 'craftr_consent';
    var CONSENT_DAYS = 180;
    var TOAST_MS = 6000;
    var TOAST_ANNOUNCE_MS = 100;

    /**
     * Read a cookie by name.
     * @param {string} name Cookie name.
     * @returns {string|null} The decoded value, or null if absent.
     */
    function getCookie(name) {
        var parts = document.cookie ? document.cookie.split('; ') : [];
        for (var i = 0; i < parts.length; i += 1) {
            var eq = parts[i].indexOf('=');
            if (parts[i].slice(0, eq) === name) {
                return decodeURIComponent(parts[i].slice(eq + 1));
            }
        }
        return null;
    }

    /**
     * Write a first-party cookie (SameSite=Lax, Secure on https).
     * @param {string} name Cookie name.
     * @param {string} value Cookie value.
     * @param {number} days Lifetime in days.
     */
    function setCookie(name, value, days) {
        var expires = new Date(Date.now() + days * 864e5).toUTCString();
        var secure = window.location.protocol === 'https:' ? '; Secure' : '';
        document.cookie = name + '=' + encodeURIComponent(value) +
            '; expires=' + expires + '; path=/; SameSite=Lax' + secure;
    }

    /**
     * Expire a cookie on this exact host only, in both forms.
     *
     * Craftr is one of several apps on subdomains of dominicfrancis.co.uk.
     * GA is configured with cookie_domain set to this hostname, which
     * writes an explicit Domain attribute; a cookie set without one is
     * host-only. The two are different cookies, so each is expired once.
     * The parent domain is never named, because deleting there could
     * remove a sibling site's cookies.
     * @param {string} name Cookie name.
     */
    function deleteCookie(name) {
        var expired = name +
            '=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/';
        document.cookie = expired;
        document.cookie = expired + '; domain=' + window.location.hostname;
    }

    // True once this page load has cleared the analytics cookies. It
    // only stops repeat attempts within one page load. A _ga cookie set
    // on a parent domain cannot be removed from here, so it is retried
    // once on each page load, which is harmless; a cookie that survives
    // is expected, not an error.
    var analyticsCookiesCleared = false;

    /**
     * Delete Google Analytics cookies (_ga, _ga_<id> and _gid), at most
     * once per page load unless analytics has run again since.
     */
    function deleteAnalyticsCookies() {
        if (analyticsCookiesCleared) { return; }
        analyticsCookiesCleared = true;
        document.cookie.split('; ').forEach(function (pair) {
            var name = pair.split('=')[0];
            if (name === '_ga' || name.indexOf('_ga_') === 0 || name === '_gid') {
                deleteCookie(name);
            }
        });
    }

    /**
     * Whether any Google Analytics cookie exists on this host.
     * @returns {boolean} True if one is present.
     */
    function hasAnalyticsCookies() {
        return document.cookie.split('; ').some(function (pair) {
            var name = pair.split('=')[0];
            return name === '_ga' || name.indexOf('_ga_') === 0 || name === '_gid';
        });
    }

    /**
     * Stop analytics on this page after the visitor rejects, then clear
     * its cookies. Safe to call when analytics never loaded.
     */
    function disableAnalytics() {
        var id = document.body.getAttribute('data-ga-id');
        if (id && window.craftrAnalyticsLoaded) {
            window['ga-disable-' + id] = true;
            if (typeof window.gtag === 'function') {
                window.gtag('consent', 'update', { analytics_storage: 'denied' });
            }
        }
        deleteAnalyticsCookies();
    }

    /** Inject gtag.js and configure it. Runs at most once per page. */
    function loadAnalytics() {
        var id = document.body.getAttribute('data-ga-id');
        if (!id) { return; }
        // Analytics may set fresh cookies from here on, so a later
        // reject on this page has something new to clear.
        analyticsCookiesCleared = false;
        if (window.craftrAnalyticsLoaded) {
            // Accepting again after a reject on this page: undo the
            // disable rather than leaving analytics off until reload.
            window['ga-disable-' + id] = false;
            if (typeof window.gtag === 'function') {
                window.gtag('consent', 'update', { analytics_storage: 'granted' });
            }
            return;
        }
        window.craftrAnalyticsLoaded = true;
        window.dataLayer = window.dataLayer || [];
        window.gtag = function () { window.dataLayer.push(arguments); };
        window.gtag('js', new Date());
        window.gtag('config', id, { cookie_domain: window.location.hostname });
        var script = document.createElement('script');
        script.async = true;
        script.src = 'https://www.googletagmanager.com/gtag/js?id=' + encodeURIComponent(id);
        document.head.appendChild(script);
    }

    /**
     * Move focus to the main landmark.
     *
     * Used when the element that held focus (the consent banner's button,
     * a toast's close button) is hidden or removed, which would otherwise
     * drop focus to the top of the document. The tabindex is set here
     * rather than in the HTML so main is not a tab stop; -1 makes it
     * focusable by script only.
     */
    function focusMain() {
        var main = document.getElementById('main');
        if (!main) { return; }
        if (!main.hasAttribute('tabindex')) {
            main.setAttribute('tabindex', '-1');
        }
        main.focus({ preventScroll: true });
    }

    /** Wire the consent banner, the footer reopen button and analytics. */
    function initConsent() {
        var banner = document.getElementById('consent-banner');
        if (!banner) { return; }

        var resizeObserver = null;
        var reservedSpace = null;

        /**
         * Keep focused elements clear of the fixed banner.
         *
         * The banner is position: fixed, so the browser does not know it
         * hides the bottom of the viewport. scroll-padding-bottom makes
         * focus-driven scrolling stop short of it, which is what WCAG
         * 2.4.11 (Focus Not Obscured) asks for. It is set from the live
         * height because the banner wraps at narrow widths and when text
         * is enlarged. The extra 16px is a gap so the focus ring is not
         * flush against the banner's edge.
         *
         * Scroll padding cannot help at the very end of the page, where
         * there is nothing left to scroll past, so the same space is also
         * added as bottom padding on body (see the comment inside). The
         * space is capped at the viewport height less 48px, so a banner
         * that fills a small or heavily zoomed screen still leaves a strip
         * where a focused element can show.
         */
        function reserveSpace() {
            var root = document.documentElement;
            // Measured from the banner's top edge to the bottom of the
            // viewport rather than its height alone, because the banner
            // floats a little above the bottom edge and that gap is also
            // covered ground.
            var covered = root.clientHeight -
                banner.getBoundingClientRect().top;
            var space = Math.min(
                Math.ceil(Math.max(covered, 0)) + 16,
                Math.max(root.clientHeight - 48, 0)
            );
            // Skip the write when nothing changed. The padding can add a
            // scrollbar, which re-wraps the banner and fires the observer
            // again; an unchanged value stops that loop.
            if (space === reservedSpace) { return; }
            reservedSpace = space;
            // The padding goes on body, not html. body is border-box with
            // min-height 100vh, so on a short page the padding sits inside
            // that height: the footer moves up clear of the banner and the
            // page still does not scroll. On a long page it adds room at
            // the end, so the last links can scroll clear. Either way the
            // decision never depends on the page height, which changes as
            // fonts load and FAQ answers open.
            root.style.scrollPaddingBottom = space + 'px';
            document.body.style.paddingBottom = space + 'px';
        }

        /** Stop reserving space once the banner is gone. */
        function releaseSpace() {
            if (resizeObserver) {
                resizeObserver.disconnect();
                resizeObserver = null;
            }
            window.removeEventListener('resize', reserveSpace);
            document.documentElement.style.scrollPaddingBottom = '';
            document.body.style.paddingBottom = '';
            reservedSpace = null;
        }

        function show() {
            banner.hidden = false;
            reserveSpace();
            if (!resizeObserver && 'ResizeObserver' in window) {
                // Deferred a frame so the layout this changes is not
                // measured again inside the same observer delivery.
                resizeObserver = new ResizeObserver(function () {
                    window.requestAnimationFrame(reserveSpace);
                });
                resizeObserver.observe(banner);
            }
            window.addEventListener('resize', reserveSpace);
            var first = banner.querySelector('[data-consent]');
            if (first && getCookie(CONSENT_COOKIE)) { first.focus(); }
        }

        banner.addEventListener('click', function (event) {
            var choice = event.target.closest('[data-consent]');
            if (!choice) { return; }
            var value = choice.getAttribute('data-consent');
            setCookie(CONSENT_COOKIE, value, CONSENT_DAYS);
            var hadFocus = banner.contains(document.activeElement);
            banner.hidden = true;
            releaseSpace();
            // The chosen button just vanished with the banner. Send focus
            // to main so keyboard and screen reader users keep their place
            // (the footer "Cookie settings" button reopens the banner).
            if (hadFocus) { focusMain(); }
            if (value === 'granted') {
                loadAnalytics();
            } else {
                disableAnalytics();
            }
        });

        document.querySelectorAll('[data-consent-open]').forEach(function (button) {
            button.addEventListener('click', show);
        });

        var stored = getCookie(CONSENT_COOKIE);
        if (stored === 'granted') {
            loadAnalytics();
        } else if (stored === 'denied') {
            if (hasAnalyticsCookies()) { disableAnalytics(); }
        } else {
            show();
        }
    }

    /**
     * Dismiss a toast with a short fade.
     * @param {HTMLElement} toast The toast element.
     * @param {HTMLElement} announcement Its text copy in a live region.
     */
    function dismissToast(toast, announcement) {
        if (toast.contains(document.activeElement)) { focusMain(); }
        toast.classList.add('is-leaving');
        window.setTimeout(function () {
            toast.remove();
            announcement.remove();
        }, 320);
    }

    /**
     * Add a close button, hover and focus pause, and an auto-dismiss
     * timer to a visible toast.
     * @param {HTMLElement} toast The toast element.
     * @param {HTMLElement} announcement Its text copy in a live region.
     */
    function activateToast(toast, announcement) {
        var timer = null;
        var hovered = false;
        var focused = false;

        function start() {
            window.clearTimeout(timer);
            timer = window.setTimeout(function () {
                dismissToast(toast, announcement);
            }, TOAST_MS);
        }
        function update() {
            if (hovered || focused) {
                window.clearTimeout(timer);
            } else {
                start();
            }
        }

        var close = document.createElement('button');
        close.type = 'button';
        close.className = 'toast__close';
        close.setAttribute('aria-label', 'Dismiss message');
        close.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg>';
        close.addEventListener('click', function () {
            // Stop the auto-dismiss timer so it cannot fire on a toast
            // that is already leaving.
            window.clearTimeout(timer);
            dismissToast(toast, announcement);
        });
        toast.appendChild(close);

        toast.addEventListener('mouseenter', function () {
            hovered = true; update();
        });
        toast.addEventListener('mouseleave', function () {
            hovered = false; update();
        });
        toast.addEventListener('focusin', function () {
            focused = true; update();
        });
        toast.addEventListener('focusout', function () {
            focused = false; update();
        });
        start();
    }

    /**
     * Turn the server-rendered messages into toasts and announcements.
     *
     * The live regions are empty, visually hidden and text-only. Screen
     * readers often ignore text that was already in a live region when the
     * page arrived, so each message's text is inserted a moment later,
     * which they do announce. Errors go to the assertive role="alert"
     * region, everything else to role="status". The visible card, with its
     * dismiss button, lives in the separate .toast-stack so the button is
     * never part of the announced text; the card's own text is aria-hidden
     * so it is not read twice.
     */
    function initToasts() {
        var source = document.getElementById('toast-source');
        var polite = document.getElementById('toast-region');
        var assertive = document.getElementById('toast-region-alert');
        var stack = document.getElementById('toast-stack');
        if (!source || !polite || !assertive || !stack) { return; }

        var items = Array.prototype.slice.call(
            source.querySelectorAll('[data-toast-source]')
        );
        if (!items.length) { return; }

        window.setTimeout(function () {
            items.forEach(function (item) {
                var toast = document.createElement('div');
                toast.className = item.className;
                toast.setAttribute('data-toast', '');
                var text = item.querySelector('.toast__text');
                var card = text.cloneNode(true);
                card.setAttribute('aria-hidden', 'true');
                toast.appendChild(card);
                var isError = toast.classList.contains('toast--error');
                var announcement = document.createElement('div');
                announcement.textContent = text.textContent;
                (isError ? assertive : polite).appendChild(announcement);
                stack.appendChild(toast);
                activateToast(toast, announcement);
            });
            source.remove();
        }, TOAST_ANNOUNCE_MS);
    }

    /** Mobile menu: toggle, Escape to close, close on link click. */
    function initNav() {
        var button = document.querySelector('.menu-button');
        var nav = document.getElementById('site-nav');
        if (!button || !nav) { return; }

        function setOpen(open) {
            button.setAttribute('aria-expanded', String(open));
            nav.classList.toggle('is-open', open);
        }

        button.addEventListener('click', function () {
            setOpen(button.getAttribute('aria-expanded') !== 'true');
        });
        document.addEventListener('keydown', function (event) {
            if (event.key === 'Escape' && button.getAttribute('aria-expanded') === 'true') {
                setOpen(false);
                button.focus();
            }
        });
        nav.addEventListener('click', function (event) {
            if (event.target.closest('a')) { setOpen(false); }
        });
    }

    /**
     * Wire up any "Go Back" button (the error pages use one).
     *
     * Falls back to the homepage when there is no earlier entry, which is
     * the case for a visitor who landed straight on a broken link.
     */
    function initGoBack() {
        document.querySelectorAll('[data-go-back]').forEach(function (button) {
            button.addEventListener('click', function () {
                if (window.history.length > 1) {
                    window.history.back();
                } else {
                    window.location.href = '/';
                }
            });
        });
    }

    initNav();
    initGoBack();
    initToasts();
    initConsent();
}());
