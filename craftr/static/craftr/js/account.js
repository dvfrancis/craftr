/* Account page: drives the native <dialog> used to confirm account deletion.
   Without this script the Delete Account button does nothing, which is the
   safe failure for a destructive action. */
(function () {
    'use strict';

    document.querySelectorAll('[data-dialog-open]').forEach(function (trigger) {
        var dialog = document.getElementById(trigger.getAttribute('data-dialog-open'));
        if (!dialog || typeof dialog.showModal !== 'function') {
            return;
        }

        trigger.addEventListener('click', function () {
            dialog.showModal();
        });

        dialog.querySelectorAll('[data-dialog-close]').forEach(function (button) {
            button.addEventListener('click', function () {
                dialog.close();
            });
        });

        // A click on the backdrop lands on the dialog element itself.
        dialog.addEventListener('click', function (event) {
            if (event.target === dialog) {
                dialog.close();
            }
        });
    });
})();
