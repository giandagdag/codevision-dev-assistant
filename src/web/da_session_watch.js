// Fix G40 A5: a click that is refused because of the session takes the page to the sign-in page.
// The server says where to go (`go`, web/da_sign_in.py). One jump per page, whatever the number of
// calls that are refused at the same moment.
(function () {
    const realFetch = window.fetch;
    let leaving = false;
    let role = null;  // the role this page was drawn with: the first one an answer names

    function leave(address, wait) {
        if (leaving) { return; }
        leaving = true;
        if (address === '/login') {  // the idle time: come back to this page after the sign-in
            const here = window.location.pathname + window.location.search;
            address += '?next=' + encodeURIComponent(here);
        }
        setTimeout(function () {
            // replace: the Back button must not open the page that has just ended
            if (address) { window.location.replace(address); } else { window.location.reload(); }
        }, wait);
    }

    window.fetch = async function (target) {
        const answer = await realFetch.apply(window, arguments);
        const address = new URL((target && target.url) || target, window.location.href);
        if (address.origin !== window.location.origin || !address.pathname.startsWith('/_dash')) {
            return answer;
        }
        if (answer.status === 401 || answer.status === 403) {
            const body = await answer.clone().json().catch(function () { return {}; });
            if (body && typeof body.go === 'string') {
                leave(body.go, 0);
                return new Promise(function () {});  // the page is leaving: Dash shows no error
            }
        }
        const now = answer.headers.get('X-DA-Role');
        if (now) {
            // Wait a moment, so Dash can use this answer first (the address of a new request).
            if (role === 'Admin' && now === 'Developer') { leave('', 300); }
            role = role || now;
        }
        return answer;
    };
})();
