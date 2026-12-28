const menuToggle = document.getElementById('menu-toggle');
const navigation = document.getElementById('navigation');

if (menuToggle && navigation) {
    menuToggle.addEventListener('click', () => {
        const isOpen = navigation.classList.toggle('is-open');
        menuToggle.setAttribute('aria-expanded', String(isOpen));
        menuToggle.setAttribute('aria-label', isOpen ? 'Close navigation' : 'Open navigation');
    });

    navigation.addEventListener('click', (event) => {
        if (event.target instanceof Element && event.target.closest('a')) {
            navigation.classList.remove('is-open');
            menuToggle.setAttribute('aria-expanded', 'false');
            menuToggle.setAttribute('aria-label', 'Open navigation');
        }
    });
}

const revealSections = document.querySelectorAll('.scroll-reveal-section');

if (revealSections.length) {
    document.documentElement.classList.add('reveal-enabled');

    if ('IntersectionObserver' in window) {
        const revealObserver = new IntersectionObserver((entries, observer) => {
            entries.forEach((entry) => {
                if (entry.isIntersecting) {
                    entry.target.classList.add('is-visible');
                    observer.unobserve(entry.target);
                }
            });
        }, {
            threshold: 0.18,
            rootMargin: '0px 0px -40px',
        });

        revealSections.forEach((section) => {
            revealObserver.observe(section);
        });
    } else {
        revealSections.forEach((section) => section.classList.add('is-visible'));
    }
}

document.querySelectorAll('[data-event-slider]').forEach((slider) => {
    const track = slider.querySelector('[data-event-slider-track]');
    const previousButton = slider.querySelector('[data-event-slider-prev]');
    const nextButton = slider.querySelector('[data-event-slider-next]');

    if (!track || !previousButton || !nextButton) {
        return;
    }

    const updateButtons = () => {
        const maxScroll = track.scrollWidth - track.clientWidth;
        previousButton.disabled = maxScroll <= 1 || track.scrollLeft <= 1;
        nextButton.disabled = maxScroll <= 1 || track.scrollLeft >= maxScroll - 1;
    };
    const scrollTrack = (direction) => {
        const prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        track.scrollBy({
            left: direction * track.clientWidth * 0.8,
            behavior: prefersReducedMotion ? 'auto' : 'smooth',
        });
    };

    previousButton.addEventListener('click', () => {
        scrollTrack(-1);
    });
    nextButton.addEventListener('click', () => {
        scrollTrack(1);
    });
    track.addEventListener('scroll', updateButtons, { passive: true });
    window.addEventListener('resize', updateButtons);
    updateButtons();
});