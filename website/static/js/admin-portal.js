const sidebar = document.getElementById('portal-sidebar');
const collapseButton = document.getElementById('portal-sidebar-collapse');
const mobileButton = document.getElementById('portal-mobile-menu');

if (collapseButton && sidebar) {
    collapseButton.addEventListener('click', () => {
        const collapsed = document.body.classList.toggle('portal-sidebar-collapsed');
        collapseButton.setAttribute('aria-expanded', String(!collapsed));
        try {
            localStorage.setItem('portalSidebarCollapsed', collapsed ? '1' : '0');
        } catch (error) {}
    });

    try {
        if (localStorage.getItem('portalSidebarCollapsed') === '1') {
            document.body.classList.add('portal-sidebar-collapsed');
            collapseButton.setAttribute('aria-expanded', 'false');
        }
    } catch (error) {}
}

if (mobileButton && sidebar) {
    mobileButton.addEventListener('click', () => {
        const open = sidebar.classList.toggle('open');
        mobileButton.setAttribute('aria-expanded', String(open));
    });
}

const initializeRsvpDataTable = () => {
    const wrap = document.getElementById('rsvp-table-wrap');
    if (!wrap) return;

    const table = wrap.querySelector('table');
    if (!table) return;

    table.id = 'rsvp-result-table';
    table.classList.add('rsvp-data-table');

    table.querySelectorAll('tbody tr').forEach((row) => {
        row.querySelectorAll('td').forEach((cell) => {
            if (cell.classList.contains('field-status')) {
                const status = cell.textContent.trim().toLowerCase();
                if (status) {
                    cell.innerHTML = `<span class="rsvp-status ${status}">${cell.textContent.trim()}</span>`;
                }
            }
        });
    });

    if (window.jQuery && window.jQuery.fn && window.jQuery.fn.DataTable) {
        window.jQuery(table).DataTable({
            pageLength: 25,
            lengthMenu: [10, 25, 50, 100],
            order: [[5, 'desc']],
            columnDefs: [
                { orderable: false, targets: 0 },
            ],
            language: {
                search: 'Search RSVPs:',
                lengthMenu: 'Show _MENU_',
                info: 'Showing _START_–_END_ of _TOTAL_ RSVPs',
                emptyTable: 'No RSVPs found',
                paginate: {
                    previous: 'Previous',
                    next: 'Next',
                },
            },
            responsive: true,
            autoWidth: false,
            dom: '<"rsvp-dt-top"lf>rt<"rsvp-dt-bottom"ip>',
        });
    }
};

if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initializeRsvpDataTable);
} else {
    initializeRsvpDataTable();
}
