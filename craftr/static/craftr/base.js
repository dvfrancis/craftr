/**
 * Craftr site-wide behaviour: mobile navigation, message toasts, and
 * cookie consent with consent-gated Google Analytics.
 *
 * Google Analytics is never in the HTML. loadAnalytics() injects it only
 * once the visitor has granted consent (now or on an earlier visit).
 */
(function () {
    'use strict';

    document.documentElement.classList.add('js');

    var CONSENT_COOKIE = 'craftr_consent';
    var CONSENT_DAYS = 180;
    var TOAST_MS = 6000;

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
     * Expire a cookie on this host and on the parent domains it may use.
     * @param {string} name Cookie name.
     */
    function deleteCookie(name) {
        var host = window.location.hostname.split('.');
        var domains = [''];
        for (var i = 0; i < host.length - 1; i += 1) {
            domains.push('; domain=.' + host.slice(i).join('.'));
        }
        domains.forEach(function (domain) {
            document.cookie = name + '=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/' + domain;
        });
    }

    /** Delete Google Analytics cookies (_ga and _ga_<id>). */
    function deleteAnalyticsCookies() {
        document.cookie.split('; ').forEach(function (pair) {
            var name = pair.split('=')[0];
            if (name === '_ga' || name.indexOf('_ga_') === 0 || name === '_gid') {
                deleteCookie(name);
            }
        });
    }

    /** Inject gtag.js and configure it. Runs at most once per page. */
    function loadAnalytics() {
        var id = document.body.getAttribute('data-ga-id');
        if (!id || window.craftrAnalyticsLoaded) { return; }
        window.craftrAnalyticsLoaded = true;
        window.dataLayer = window.dataLayer || [];
        window.gtag = function () { window.dataLayer.push(arguments); };
        window.gtag('js', new Date());
        window.gtag('config', id, { anonymize_ip: true });
        var script = document.createElement('script');
        script.async = true;
        script.src = 'https://www.googletagmanager.com/gtag/js?id=' + encodeURIComponent(id);
        document.head.appendChild(script);
    }

    /** Wire the consent banner, the footer reopen button and analytics. */
    function initConsent() {
        var banner = document.getElementById('consent-banner');
        if (!banner) { return; }

        function show() {
            banner.hidden = false;
            var first = banner.querySelector('[data-consent]');
            if (first && getCookie(CONSENT_COOKIE)) { first.focus(); }
        }

        banner.addEventListener('click', function (event) {
            var choice = event.target.closest('[data-consent]');
            if (!choice) { return; }
            var value = choice.getAttribute('data-consent');
            setCookie(CONSENT_COOKIE, value, CONSENT_DAYS);
            banner.hidden = true;
            if (value === 'granted') {
                loadAnalytics();
            } else {
                deleteAnalyticsCookies();
            }
        });

        document.querySelectorAll('[data-consent-open]').forEach(function (button) {
            button.addEventListener('click', show);
        });

        var stored = getCookie(CONSENT_COOKIE);
        if (stored === 'granted') {
            loadAnalytics();
        } else if (stored === 'denied') {
            deleteAnalyticsCookies();
        } else {
            show();
        }
    }

    /**
     * Dismiss a toast with a short fade.
     * @param {HTMLElement} toast The toast element.
     */
    function dismissToast(toast) {
        toast.classList.add('is-leaving');
        window.setTimeout(function () { toast.remove(); }, 320);
    }

    /** Add a close button and auto-dismiss timer to each server toast. */
    function initToasts() {
        document.querySelectorAll('[data-toast]').forEach(function (toast) {
            var close = document.createElement('button');
            close.type = 'button';
            close.className = 'toast__close';
            close.setAttribute('aria-label', 'Dismiss message');
            close.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg>';
            close.addEventListener('click', function () { dismissToast(toast); });
            toast.appendChild(close);
            window.setTimeout(function () { dismissToast(toast); }, TOAST_MS);
        });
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

    initNav();
    initToasts();
    initConsent();
}());
