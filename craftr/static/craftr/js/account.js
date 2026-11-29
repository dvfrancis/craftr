/* Account page: asks for confirmation before an account is deleted.
   The Delete Account control is a real form, so without this script (or
   without <dialog> support) it submits straight away. That is deliberate:
   a visitor who cannot see the dialog must still be able to exercise the
   right to erase their account. The view needs no confirmation field. */
(function () {
    'use strict';

    if (typeof HTMLDialogElement !== 'function') {
        return;
    }

    document.querySelectorAll('[data-dialog-form]').forEach(function (form) {
        var dialog = document.getElementById(form.getAttribute('data-dialog-form'));
        if (!dialog || typeof dialog.showModal !== 'function') {
            return;
        }

        form.addEventListener('submit', function (event) {
            event.preventDefault();
            dialog.showModal();
        });

        dialog.querySelectorAll('[data-dialog-close]').forEach(function (button) {
            button.addEventListener('click', function () {
                dialog.close();
            });
        });

        // A click on the backdrop reports the dialog as its target, and so
        // does one in the dialog's own padding, so compare the position
        // with the dialog's box instead.
        dialog.addEventListener('click', function (event) {
            var box = dialog.getBoundingClientRect();
            var outside = event.clientX < box.left
                || event.clientX > box.right
                || event.clientY < box.top
                || event.clientY > box.bottom;
            if (event.target === dialog && outside) {
                dialog.close();
            }
        });
    });
})();
