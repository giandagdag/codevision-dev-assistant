// Fix G40 C7 (issue #228): the Home search is a plain form that puts its text in the address. So the
// text is checked first; a number of a customer never reaches the address or the server's log.
(function () {
    const FAILED = 'Your search could not be checked, so it has not started. Please try again.';

    document.addEventListener('submit', async function (event) {
        const box = event.target.querySelector('#da-home-search');
        if (!box) { return; }
        event.preventDefault();
        const text = box.value;
        let problem = FAILED;
        try {
            const answer = await window.fetch('/_dash-da-search-check', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({text: text}),
            });
            if (answer.ok) { problem = (await answer.json()).problem; }
        } catch (error) { /* no answer: FAILED is shown */ }
        const line = document.getElementById('da-home-search-problem');
        if (line) { line.textContent = problem; }
        // `text`, not the box: only what was checked goes into the address.
        if (!problem) { window.location.search = '?q=' + encodeURIComponent(text); }
    });
})();
