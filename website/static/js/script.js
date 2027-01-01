const menuToggle = document.getElementById('menu-toggle');
const navigation = document.getElementById('navigation');
const navigationBackdrop = document.querySelector('.navigation-backdrop');
const siteHeader = document.querySelector('.site-header');

if (menuToggle && navigation) {
    const mobileNavigationMedia = window.matchMedia('(max-width: 800px)');
    navigation.setAttribute('aria-hidden', String(mobileNavigationMedia.matches));

    const setNavigationOpen = (isOpen, restoreFocus = false) => {
        navigation.classList.toggle('is-open', isOpen);
        navigation.setAttribute('aria-hidden', String(!isOpen && mobileNavigationMedia.matches));
        menuToggle.setAttribute('aria-expanded', String(isOpen));
        menuToggle.setAttribute('aria-label', isOpen ? 'Close navigation' : 'Open navigation');
        document.body.classList.toggle('menu-open', isOpen);
        siteHeader?.classList.toggle('menu-open', isOpen);

        if (restoreFocus) {
            menuToggle.focus();
        }
    };

    menuToggle.addEventListener('click', () => {
        const isOpen = !navigation.classList.contains('is-open');
        setNavigationOpen(isOpen);

        if (isOpen) {
            navigation.querySelector('a')?.focus();
        }
    });

    navigation.addEventListener('click', (event) => {
        if (event.target instanceof Element && event.target.closest('a')) {
            setNavigationOpen(false);
        }
    });

    navigationBackdrop?.addEventListener('click', () => setNavigationOpen(false, true));

    document.addEventListener('keydown', (event) => {
        if (event.key === 'Escape' && navigation.classList.contains('is-open')) {
            setNavigationOpen(false, true);
        }
    });

    mobileNavigationMedia.addEventListener('change', (event) => {
        setNavigationOpen(false);
        navigation.setAttribute('aria-hidden', String(event.matches));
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

const sponsorshipContactDialog = document.getElementById('sponsorship-contact-dialog');

if (sponsorshipContactDialog && typeof sponsorshipContactDialog.showModal === 'function') {
    document.querySelectorAll('[data-contact-modal-open]').forEach((button) => {
        button.addEventListener('click', () => sponsorshipContactDialog.showModal());
    });

    sponsorshipContactDialog.querySelector('[data-contact-modal-close]')?.addEventListener('click', () => {
        sponsorshipContactDialog.close();
    });

    sponsorshipContactDialog.addEventListener('click', (event) => {
        if (event.target === sponsorshipContactDialog) {
            sponsorshipContactDialog.close();
        }
    });
}