window.deleteReport = async function(id) {
    if(!confirm("Are you sure you want to delete this report?")) return;
    
    const token = localStorage.getItem('gstguard_token');
    const response = await fetch(`http://127.0.0.1:8000/reports/${id}`, {
        method: 'DELETE',
        headers: { 'Authorization': `Bearer ${token}` }
    });
    
    if(response.ok) {
        if (window.loadDashboardData) {
            window.loadDashboardData();
        }
    } else {
        alert("Failed to delete the report. Make sure you are authorized.");
    }
};

window.reviewIncident = function(btn) {
    const type = btn.getAttribute('data-type');
    const desc = btn.getAttribute('data-desc');
    alert(`INCIDENT REVIEW\n\nType: ${type}\nDetails: ${desc}\n\nSuggested Action: Discuss with the client to file an amendment or pass a localized adjustment before GSTR-3B filing.`);
};

document.addEventListener('DOMContentLoaded', () => {
    
    // Elements Setup
    const landingView = document.getElementById('landing-view');
    const loginView = document.getElementById('login-view');
    const appView = document.getElementById('app-view');
    const loginForm = document.getElementById('login-form');
    const signInBtn = document.getElementById('sign-in-btn');
    const logoutBtn = document.getElementById('logout-btn');
    const backToLandingBtn = document.getElementById('back-to-landing-btn');
    const viewSiteBtn = document.getElementById('view-site-btn');
    const openLoginTriggers = document.querySelectorAll('.open-login-trigger');
    const navLinks = document.querySelectorAll('.nav-link');
    const pages = document.querySelectorAll('.page');
    const pageTitle = document.getElementById('current-page-title');

    function showView(viewName) {
        [landingView, loginView, appView].forEach(v => {
            if (!v) return;
            v.classList.remove('active');
            v.style.display = 'none';
        });

        if (viewName === 'landing' && landingView) {
            landingView.classList.add('active');
            landingView.style.display = 'block';
            window.scrollTo({ top: 0, behavior: 'smooth' });
        } else if (viewName === 'login' && loginView) {
            loginView.classList.add('active');
            loginView.style.display = 'block';
        } else if (viewName === 'app' && appView) {
            appView.classList.add('active');
            appView.style.display = 'flex';
        }
    }

    // === SPA NAVIGATION LOGIC ===
    openLoginTriggers.forEach(trigger => {
        trigger.addEventListener('click', (e) => {
            e.preventDefault();
            const token = localStorage.getItem('gstguard_token');
            if (token) {
                showView('app');
                initCharts();
                loadDashboardData();
            } else {
                showView('login');
            }
        });
    });

    if (backToLandingBtn) {
        backToLandingBtn.addEventListener('click', () => {
            showView('landing');
        });
    }

    if (viewSiteBtn) {
        viewSiteBtn.addEventListener('click', () => {
            showView('landing');
        });
    }
    
    // Login Submission
    if(signInBtn) {
        signInBtn.addEventListener('click', async (e) => {
            e.preventDefault();
            console.log("Sign In triggered");
            
            const emailInput = document.getElementById('email').value;
            const passwordInput = document.getElementById('password').value;
            
            try {
                const formData = new URLSearchParams();
                formData.append('username', emailInput);
                formData.append('password', passwordInput);

                const response = await fetch('http://127.0.0.1:8000/login', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
                    body: formData
                });
                
                if (!response.ok) {
                    alert("Invalid Credentials. Please use harshit@gmail.com / 123456 or demo@gstguard.com / password123");
                    return;
                }
                const data = await response.json();
                localStorage.setItem('gstguard_token', data.access_token);
                
                showView('app');
                initCharts(); 
                loadDashboardData(); 
            } catch (err) {
                console.error("Login failed:", err);
                alert("Could not connect to backend server");
            }
        });
    }

    // Logout
    if(logoutBtn) {
        logoutBtn.addEventListener('click', () => {
            localStorage.removeItem('gstguard_token');
            showView('landing');
        });
    }

    // Sidebar Navigation
    navLinks.forEach(link => {
        link.addEventListener('click', (e) => {
            e.preventDefault();
            
            // Remove active class from all links
            navLinks.forEach(l => l.classList.remove('active'));
            
            // Add active class to clicked link
            link.classList.add('active');
            
            // Get target page id
            const targetId = link.getAttribute('data-target');
            
            // Update Page Title
            if(pageTitle) {
                pageTitle.textContent = link.textContent.trim();
            }

            // Hide all pages, show target page
            pages.forEach(page => {
                if(page.id === targetId) {
                    page.classList.add('active');
                } else {
                    page.classList.remove('active');
                }
            });
        });
    });

    // Client Switcher Dropdown Toggle
    const clientSwitcherBtn = document.getElementById('client-switcher-btn');
    const csDropdown = document.getElementById('cs-dropdown');
    
    if (clientSwitcherBtn && csDropdown) {
        clientSwitcherBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            if (csDropdown.style.display === 'none') {
                csDropdown.style.display = 'block';
            } else {
                csDropdown.style.display = 'none';
            }
        });
        
        // Close when clicking outside
        document.addEventListener('click', () => {
            csDropdown.style.display = 'none';
        });
    }

    // === CHART.JS INITIALIZATION ===
    let chartsInitialized = false;
    let comparisonChartInstance = null;
    let errorChartInstance = null;
    let cachedFindings = [];

    function switchWorkspacePage(targetId) {
        navLinks.forEach(l => {
            if (l.getAttribute('data-target') === targetId) {
                l.classList.add('active');
                if (pageTitle) pageTitle.textContent = l.textContent.trim();
            } else {
                l.classList.remove('active');
            }
        });
        pages.forEach(page => {
            if (page.id === targetId) {
                page.classList.add('active');
            } else {
                page.classList.remove('active');
            }
        });
    }

    document.querySelectorAll('[data-jump-page]').forEach(btn => {
        btn.addEventListener('click', () => {
            switchWorkspacePage(btn.getAttribute('data-jump-page'));
        });
    });

    function initCharts() {
        if(chartsInitialized) return;
        
        // 1. Comparison Bar Chart (GSTR-1 vs 3B)
        const ctxComparison = document.getElementById('comparisonChart');
        if(ctxComparison) {
            comparisonChartInstance = new Chart(ctxComparison, {
                type: 'bar',
                data: {
                    labels: ['Oct', 'Nov', 'Dec', 'Jan', 'Feb', 'Mar'],
                    datasets: [
                        {
                            label: 'GSTR-1 (Liability)',
                            data: [1200000, 1350000, 1100000, 1400000, 1250000, 1265000],
                            backgroundColor: '#0F1B2D', // Deep Navy
                            borderRadius: 6
                        },
                        {
                            label: 'GSTR-3B (Paid)',
                            data: [1200000, 1300000, 1100000, 1400000, 1250000, 1265000],
                            backgroundColor: '#EE6C4D', // Warm Coral
                            borderRadius: 6
                        }
                    ]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: {
                            position: 'top',
                            labels: {
                                usePointStyle: true,
                                padding: 20,
                                font: { family: "'Plus Jakarta Sans', sans-serif" }
                            }
                        }
                    },
                    scales: {
                        y: {
                            beginAtZero: true,
                            grid: { borderDash: [5, 5], color: '#EAE5DC' },
                            ticks: {
                                font: { family: "'JetBrains Mono', monospace" },
                                callback: function(value) {
                                    return '₹' + (value/100000) + 'L';
                                }
                            }
                        },
                        x: {
                            grid: { display: false },
                            ticks: { font: { family: "'Plus Jakarta Sans', sans-serif" } }
                        }
                    }
                }
            });
        }

        // 2. Error Distribution Doughnut Chart
        const ctxError = document.getElementById('errorChart');
        if(ctxError) {
            errorChartInstance = new Chart(ctxError, {
                type: 'doughnut',
                data: {
                    labels: ['ITC Missing in 2B', 'Rate Mismatch', 'Value Diff', 'Rounding Ops'],
                    datasets: [{
                        data: [45, 25, 20, 10],
                        backgroundColor: [
                            '#DC2626', // Error Red
                            '#EE6C4D', // Warm Coral
                            '#0F1B2D', // Deep Navy
                            '#8A919C'  // Slate Gray
                        ],
                        borderWidth: 0,
                        hoverOffset: 4
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    cutout: '70%',
                    plugins: {
                        legend: {
                            position: 'bottom',
                            labels: {
                                usePointStyle: true,
                                padding: 20,
                                font: { family: "'Plus Jakarta Sans', sans-serif" }
                            }
                        }
                    }
                }
            });
        }

        chartsInitialized = true;
    }

    // Helper for requests
    async function authFetch(url, options = {}) {
        const token = localStorage.getItem('gstguard_token');
        if (token) {
            options.headers = { ...options.headers, 'Authorization': `Bearer ${token}` };
        }
        return fetch(url, options);
    }

    // === BACKEND DATA INTEGRATION ===
    window.loadDashboardData = async function loadDashboardData(clientNameOverride = null) {
        try {
            // 1. Load Clients First
            let activeClientName = clientNameOverride;
            if (!activeClientName) {
                const currentName = document.getElementById('selected-client-name')?.textContent;
                if (currentName && currentName !== "Loading...") {
                    activeClientName = currentName;
                }
            }
            const clientsRes = await authFetch('http://127.0.0.1:8000/clients');
            if(clientsRes.ok) {
                const clients = await clientsRes.json();
                if(clients.length > 0) {
                    let activeClient = clients[0];
                    if (activeClientName) {
                        const found = clients.find(c => c.name === activeClientName);
                        if (found) activeClient = found;
                    }
                    activeClientName = activeClient.name;

                    document.getElementById('selected-client-name').textContent = activeClient.name;
                    document.getElementById('selected-client-gstin').textContent = activeClient.gstin;
                    
                    const dropdownList = document.getElementById('cs-dropdown-list');
                    if (dropdownList) {
                        dropdownList.innerHTML = '';
                        clients.forEach(c => {
                            const li = document.createElement('li');
                            li.innerHTML = `
                                <span class="cs-dropdown-item-name">${c.name}</span>
                                <span class="cs-dropdown-item-gstin mono">${c.gstin}</span>
                            `;
                            li.addEventListener('click', () => {
                                document.getElementById('selected-client-name').textContent = c.name;
                                document.getElementById('selected-client-gstin').textContent = c.gstin;
                                window.loadDashboardData(c.name);
                            });
                            dropdownList.appendChild(li);
                        });
                    }
                }
            }

            // Fallback if no clients API available
            const queryParam = activeClientName ? `?client_name=${encodeURIComponent(activeClientName)}` : '';

            // 2. Load Dashboard Stats
            const statsRes = await authFetch(`http://127.0.0.1:8000/dashboard-stats${queryParam}`);
            if(statsRes.ok) {
                const stats = await statsRes.json();
                document.getElementById('stat-clients').textContent = stats.total_clients;
                document.getElementById('stat-returns').textContent = stats.returns_filed;
                document.getElementById('stat-mismatches').textContent = stats.pending_mismatches;
                document.getElementById('stat-avg-payable').textContent = stats.avg_payable;
            }

            // 3. Load Reminders
            const remRes = await authFetch(`http://127.0.0.1:8000/reminders${queryParam}`);
            if(remRes.ok) {
                const reminders = await remRes.json();
                const tbody = document.getElementById('reminders-table-body');
                if(tbody) {
                    tbody.innerHTML = ''; // clear static
                    reminders.forEach(r => {
                        let rowClass = r.status.toLowerCase() === 'overdue' ? 'row-error' : (r.status.toLowerCase() === 'due today' ? 'row-warning' : '');
                        let statusHtml = r.status.toLowerCase() === 'complete' ? 
                            `<span class="status status-success"><i class="ph-fill ph-check-circle"></i> Complete</span>` : 
                            r.status;
                            
                        let actionHtml = '';
                        if(r.status.toLowerCase() !== 'complete') {
                            actionHtml = `
                                <div style="display: flex; gap: 8px;">
                                    <button class="btn-small btn-primary"><i class="ph ph-whatsapp-logo"></i> WhatsApp</button>
                                    <button class="btn-small" style="background: var(--c-gray-200); color: var(--c-navy-900); border: none; font-weight: 600; cursor: pointer; display: inline-flex; align-items: center; gap: 6px;"><i class="ph ph-envelope-simple"></i> Email</button>
                                </div>
                            `;
                        } else {
                            actionHtml = `<span class="text-muted">-</span>`;
                        }

                        tbody.innerHTML += `
                            <tr class="${rowClass}">
                                <td>${r.client_name}</td>
                                <td>${r.document_type}</td>
                                <td>${r.target_date}</td>
                                <td>${statusHtml}</td>
                                <td>${actionHtml}</td>
                            </tr>
                        `;
                    });
                }
            }

            // 4. Load Draft 3B Data
            const draftResUrl = activeClientName 
                ? `http://127.0.0.1:8000/draft-3b?client_name=${encodeURIComponent(activeClientName)}&month_year=March 2026`
                : 'http://127.0.0.1:8000/draft-3b?client_name=TechCorp Solutions&month_year=March 2026';
            const draftRes = await authFetch(draftResUrl);
            if(draftRes.ok) {
                const draft = await draftRes.json();
                
                const fmt = (val) => '₹' + val.toLocaleString('en-IN', {minimumFractionDigits: 2, maximumFractionDigits: 2});
                const fmtNum = (val) => val.toLocaleString('en-IN', {minimumFractionDigits: 2, maximumFractionDigits: 2});
                
                // Outward
                if (document.getElementById('out-igst')) document.getElementById('out-igst').textContent = fmt(draft.out_igst);
                if (document.getElementById('out-cgst')) document.getElementById('out-cgst').textContent = fmt(draft.out_cgst);
                if (document.getElementById('out-sgst')) document.getElementById('out-sgst').textContent = fmt(draft.out_sgst);
                const outTotal = draft.out_igst + draft.out_cgst + draft.out_sgst;
                if (document.getElementById('out-total')) document.getElementById('out-total').textContent = fmt(outTotal);
                
                // ITC
                if (document.getElementById('itc-igst')) document.getElementById('itc-igst').textContent = fmt(draft.itc_igst);
                if (document.getElementById('itc-cgst')) document.getElementById('itc-cgst').textContent = fmt(draft.itc_cgst);
                if (document.getElementById('itc-sgst')) document.getElementById('itc-sgst').textContent = fmt(draft.itc_sgst);
                const itcTotal = draft.itc_igst + draft.itc_cgst + draft.itc_sgst;
                if (document.getElementById('itc-total')) document.getElementById('itc-total').textContent = fmt(itcTotal);
                
                // Net Payable
                const netPayable = Math.max(0, outTotal - itcTotal);
                if (document.getElementById('net-payable')) document.getElementById('net-payable').textContent = fmt(netPayable);

                // --- Sync Draft 3B Table View ---
                if (document.getElementById('d3b-out-taxable')) document.getElementById('d3b-out-taxable').textContent = fmtNum(draft.out_taxable_value || 0);
                if (document.getElementById('d3b-out-igst')) document.getElementById('d3b-out-igst').textContent = fmtNum(draft.out_igst);
                if (document.getElementById('d3b-out-cgst')) document.getElementById('d3b-out-cgst').textContent = fmtNum(draft.out_cgst);
                if (document.getElementById('d3b-out-sgst')) document.getElementById('d3b-out-sgst').textContent = fmtNum(draft.out_sgst);
                
                if (document.getElementById('d3b-out-taxable-total')) document.getElementById('d3b-out-taxable-total').textContent = fmtNum(draft.out_taxable_value || 0);
                if (document.getElementById('d3b-out-igst-total')) document.getElementById('d3b-out-igst-total').textContent = fmtNum(draft.out_igst);
                if (document.getElementById('d3b-out-cgst-total')) document.getElementById('d3b-out-cgst-total').textContent = fmtNum(draft.out_cgst);
                if (document.getElementById('d3b-out-sgst-total')) document.getElementById('d3b-out-sgst-total').textContent = fmtNum(draft.out_sgst);

                if (document.getElementById('d3b-itc-igst')) document.getElementById('d3b-itc-igst').textContent = fmtNum(draft.itc_igst);
                if (document.getElementById('d3b-itc-cgst')) document.getElementById('d3b-itc-cgst').textContent = fmtNum(draft.itc_cgst);
                if (document.getElementById('d3b-itc-sgst')) document.getElementById('d3b-itc-sgst').textContent = fmtNum(draft.itc_sgst);

                if (document.getElementById('d3b-itc-igst-net')) document.getElementById('d3b-itc-igst-net').textContent = fmtNum(draft.itc_igst);
                if (document.getElementById('d3b-itc-cgst-net')) document.getElementById('d3b-itc-cgst-net').textContent = fmtNum(draft.itc_cgst);
                if (document.getElementById('d3b-itc-sgst-net')) document.getElementById('d3b-itc-sgst-net').textContent = fmtNum(draft.itc_sgst);

                if (comparisonChartInstance && (outTotal > 0 || itcTotal > 0)) {
                    comparisonChartInstance.data.datasets[0].data[5] = Math.round(outTotal);
                    comparisonChartInstance.data.datasets[1].data[5] = Math.round(netPayable);
                    comparisonChartInstance.update();
                }
            }
            // Load Recent Uploads and Errors from /reports
            const reportsUrl = activeClientName
                ? `http://127.0.0.1:8000/reports?client_name=${encodeURIComponent(activeClientName)}`
                : 'http://127.0.0.1:8000/reports';
            const reportsRes = await authFetch(reportsUrl);
            if(reportsRes.ok) {
                const reports = await reportsRes.json();
                
                // Populate Recent Uploads
                const uploadsBody = document.getElementById('recent-uploads-body');
                if (uploadsBody) {
                    uploadsBody.innerHTML = '';
                    if (reports.length === 0) {
                        uploadsBody.innerHTML = `<tr><td colspan="5" style="text-align: center; color: var(--c-ink-muted);">No uploads yet for ${activeClientName || 'this client'}.</td></tr>`;
                    } else {
                        reports.forEach(r => {
                            const lowerName = (r.filename || '').toLowerCase();
                            const iconHtml = lowerName.endsWith('.csv') ? `<i class="ph-fill ph-file-csv" style="color:#169B62"></i>` 
                                : lowerName.endsWith('.json') ? `<i class="ph-fill ph-file-code" style="color:#EE6C4D"></i>` 
                                : `<i class="ph-fill ph-file-xls" style="color:#169B62"></i>`;
                            
                            const catLabels = {
                                gstr2b: 'GSTR-2B',
                                gstr1: 'GSTR-1',
                                gstr3b: 'GSTR-3B',
                                purchase: 'Purchase Reg.',
                                reconciliation: '2B vs Books'
                            };
                            const catText = catLabels[r.doc_category] || 'Data File';
                            const returnTypeHtml = `<span class="tag tag-blue">${catText}</span>`;
                            
                            const dateHtml = new Date(r.created_at).toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' });
                            
                            const stLower = (r.status || '').toLowerCase();
                            const statusHtml = stLower === 'success' ? `<span class="status status-success"><i class="ph-fill ph-check-circle"></i> Verified (${r.rows_processed || 0} rows)</span>` 
                                : stLower === 'error' ? `<span class="status status-error"><i class="ph-fill ph-x-circle"></i> Issues Found</span>` 
                                : `<span class="status status-warning"><i class="ph-fill ph-warning-circle"></i> Review Needed</span>`;

                            uploadsBody.innerHTML += `
                                <tr>
                                    <td>${iconHtml} ${r.filename}</td>
                                    <td>${returnTypeHtml}</td>
                                    <td>${dateHtml}</td>
                                    <td>${statusHtml}</td>
                                    <td><button class="btn-icon" onclick="deleteReport('${r._id}')" title="Delete report"><i class="ph ph-trash"></i></button></td>
                                </tr>
                            `;
                        });
                    }
                }

                // Populate Mismatch Findings with real invoice-level fields
                cachedFindings = [];
                reports.forEach(r => {
                    if (r.findings && r.findings.length) {
                        r.findings.forEach(f => cachedFindings.push({ ...f, source_file: r.filename }));
                    }
                });
                renderMismatchTable();

                // Update Mismatch Distribution Doughnut Chart from real findings
                if (errorChartInstance && cachedFindings.length > 0) {
                    const typeCounts = {};
                    cachedFindings.forEach(f => {
                        const key = f.type || 'Other';
                        typeCounts[key] = (typeCounts[key] || 0) + 1;
                    });
                    errorChartInstance.data.labels = Object.keys(typeCounts);
                    errorChartInstance.data.datasets[0].data = Object.values(typeCounts);
                    errorChartInstance.update();
                }
            }
        } catch(err) {
            console.error("Failed to load dashboard data from backend:", err);
        }
    }

    function renderMismatchTable() {
        const findingsBody = document.getElementById('mismatch-table-body');
        if (!findingsBody) return;

        const searchVal = (document.querySelector('#errors .search-box input')?.value || '').trim().toLowerCase();
        const filterVal = (document.querySelector('#errors .filter-select')?.value || 'All Mismatches').toLowerCase();

        const filtered = cachedFindings.filter(f => {
            const hay = `${f.invoice_no || ''} ${f.party_name || ''} ${f.gstin || ''} ${f.type || ''} ${f.description || ''}`.toLowerCase();
            if (searchVal && !hay.includes(searchVal)) return false;
            if (filterVal.includes('itc') && !(f.type || '').toLowerCase().includes('itc') && !(f.type || '').toLowerCase().includes('2b') && !(f.type || '').toLowerCase().includes('gstin')) return false;
            if (filterVal.includes('liability') && !(f.type || '').toLowerCase().includes('arithmetic') && !(f.type || '').toLowerCase().includes('credit') && !(f.type || '').toLowerCase().includes('taxable')) return false;
            return true;
        });

        findingsBody.innerHTML = '';
        if (filtered.length === 0) {
            findingsBody.innerHTML = `<tr><td colspan="7" style="text-align: center; color: var(--c-ink-muted);">No matching discrepancies found.</td></tr>`;
            return;
        }

        const fmtInr = (val) => '₹' + Number(val || 0).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

        filtered.forEach(f => {
            const isError = (f.severity || '').toLowerCase() === 'error' || (f.type || '').toLowerCase().includes('error') || (f.type || '').toLowerCase().includes('mismatch') || (f.type || '').toLowerCase().includes('missing');
            const rowClass = isError ? 'row-error' : 'row-warning';
            const invNo = f.invoice_no || '-';
            const party = f.party_name || f.gstin || f.source_file || '-';
            const portalItc = fmtInr(f.portal_itc);
            const booksItc = fmtInr(f.books_itc);
            const diffVal = Number(f.difference || 0);
            const diffStr = (diffVal > 0 ? '+' : '') + fmtInr(diffVal);

            findingsBody.innerHTML += `
                <tr class="${rowClass}">
                    <td class="mono">${invNo}</td>
                    <td>
                        <div>${party}</div>
                        ${f.gstin ? `<small class="mono text-muted">${f.gstin}</small>` : ''}
                    </td>
                    <td class="text-right mono">${portalItc}</td>
                    <td class="text-right mono">${booksItc}</td>
                    <td class="text-right mono diff-${isError ? 'error' : 'warning'}">${diffStr}</td>
                    <td><span class="tag ${isError ? 'tag-gold' : 'tag-gray'}">${f.type}</span></td>
                    <td><button class="btn-small ${isError ? 'btn-primary' : ''}" onclick="window.reviewIncident(this)" data-type="${(f.type || '').replace(/"/g, '&quot;')}" data-desc="${(f.description || '').replace(/"/g, '&quot;')}">Review</button></td>
                </tr>
            `;
        });
    }

    const errorSearchInput = document.querySelector('#errors .search-box input');
    const errorFilterSelect = document.querySelector('#errors .filter-select');
    if (errorSearchInput) errorSearchInput.addEventListener('input', renderMismatchTable);
    if (errorFilterSelect) errorFilterSelect.addEventListener('change', renderMismatchTable);

    // Default entry: show the public landing page (user can click Sign In / Get Started to open workspace)
    showView('landing');

    // Export Errors Hook
    const exportBtns = document.querySelectorAll('.filter-actions .btn-outline');
    if (exportBtns.length > 0) {
        exportBtns.forEach(btn => {
            if(btn.textContent.includes('Export')) {
                btn.addEventListener('click', () => {
                    const token = localStorage.getItem('gstguard_token');
                    const activeCName = document.getElementById('selected-client-name')?.textContent || 'TechCorp Solutions';
                    fetch(`http://127.0.0.1:8000/export-errors?client_name=${encodeURIComponent(activeCName)}`, {
                        headers: { 'Authorization': `Bearer ${token}` }
                    }).then(res => res.blob()).then(blob => {
                        const url = window.URL.createObjectURL(blob);
                        const a = document.createElement('a');
                        a.style.display = 'none';
                        a.href = url;
                        a.download = 'mismatch_report.csv';
                        document.body.appendChild(a);
                        a.click();
                        window.URL.revokeObjectURL(url);
                    });
                });
            }
        });
    }

    // Reminders Trigger
    const sendRemBtn = document.querySelector('#reminders .btn-primary');
    if(sendRemBtn) {
        sendRemBtn.addEventListener('click', async () => {
            const token = localStorage.getItem('gstguard_token');
            const originalHtml = sendRemBtn.innerHTML;
            sendRemBtn.innerHTML = "Sending...";
            const res = await fetch('http://127.0.0.1:8000/trigger-reminders', {
                method: 'POST',
                headers: { 'Authorization': `Bearer ${token}` }
            });
            if(res.ok) {
                alert("Reminders successfully triggered in background!");
                loadDashboardData();
            }
            sendRemBtn.innerHTML = originalHtml;
        });
    }

    // PDF Download Trigger
    const pdfBtn = document.querySelector('#draft-3b .btn-primary');
    if(pdfBtn) {
        pdfBtn.addEventListener('click', () => {
            const token = localStorage.getItem('gstguard_token');
            const activeCName = document.getElementById('selected-client-name')?.textContent || 'TechCorp Solutions';
            fetch(`http://127.0.0.1:8000/export-draft-3b-pdf?client_name=${encodeURIComponent(activeCName)}&month_year=March 2026`, {
                headers: { 'Authorization': `Bearer ${token}` }
            }).then(res => res.blob()).then(blob => {
                const url = window.URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;
                a.download = `draft_gstr3b_${activeCName.replace(/\s+/g, '_')}.pdf`;
                document.body.appendChild(a);
                a.click();
                window.URL.revokeObjectURL(url);
            });
        });
    }

    // Drag and Drop Visual Feedback (Upload Zone)
    const dropZone = document.getElementById('drop-zone');
    const fileInput = document.getElementById('file-input');

    if(dropZone) {
        ['dragenter', 'dragover', 'dragleave', 'drop'].forEach(eventName => {
            dropZone.addEventListener(eventName, preventDefaults, false);
        });

        function preventDefaults(e) {
            e.preventDefault();
            e.stopPropagation();
        }

        ['dragenter', 'dragover'].forEach(eventName => {
            dropZone.addEventListener(eventName, () => {
                dropZone.classList.add('dragover');
            }, false);
        });

        ['dragleave', 'drop'].forEach(eventName => {
            dropZone.addEventListener(eventName, () => {
                dropZone.classList.remove('dragover');
            }, false);
        });

        dropZone.addEventListener('drop', (e) => {
            let dt = e.dataTransfer;
            let files = dt.files;
            handleFiles(files);
        });
        
        fileInput.addEventListener('change', function() {
            handleFiles(this.files);
        });
        
        function renderUploadResult(result) {
            const card = document.getElementById('upload-result-card');
            if (!card) return;
            const s = result.summary || {};
            const findings = result.findings || [];
            const fmtInr = (val) => '₹' + Number(val || 0).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

            document.getElementById('result-title').textContent = result.filename || 'Document Processed';
            document.getElementById('result-subtitle').textContent = result.message || '';

            const badge = document.getElementById('result-status-badge');
            const st = (result.status || 'success').toLowerCase();
            badge.className = `status ${st === 'success' ? 'status-success' : st === 'error' ? 'status-error' : 'status-warning'}`;
            badge.innerHTML = st === 'success'
                ? '<i class="ph-fill ph-check-circle"></i> Clean Match'
                : st === 'error'
                ? `<i class="ph-fill ph-x-circle"></i> ${findings.length} Discrepancies`
                : `<i class="ph-fill ph-warning-circle"></i> ${findings.length} Review Items`;

            const grid = document.getElementById('result-metrics-grid');
            if (result.doc_category === 'reconciliation') {
                grid.innerHTML = `
                    <div class="result-metric-box"><span class="result-metric-label">Matched Invoices</span><span class="result-metric-val">${s.matched_count ?? 0}</span></div>
                    <div class="result-metric-box"><span class="result-metric-label">Portal 2B ITC</span><span class="result-metric-val">${fmtInr(s.portal_itc)}</span></div>
                    <div class="result-metric-box"><span class="result-metric-label">Books ITC</span><span class="result-metric-val">${fmtInr(s.books_itc)}</span></div>
                    <div class="result-metric-box"><span class="result-metric-label">Net Difference</span><span class="result-metric-val">${fmtInr(s.net_itc_diff)}</span></div>
                `;
            } else {
                const isOutward = result.doc_category === 'gstr1';
                grid.innerHTML = `
                    <div class="result-metric-box"><span class="result-metric-label">Detected Format</span><span class="result-metric-val" style="font-size:15px;">${s.doc_type || result.doc_category}</span></div>
                    <div class="result-metric-box"><span class="result-metric-label">Invoices Parsed</span><span class="result-metric-val">${s.invoice_count ?? result.rows_processed ?? 0}</span></div>
                    <div class="result-metric-box"><span class="result-metric-label">Taxable Value</span><span class="result-metric-val">${fmtInr(s.taxable_value)}</span></div>
                    <div class="result-metric-box"><span class="result-metric-label">${isOutward ? 'Outward Tax' : 'Eligible ITC'}</span><span class="result-metric-val">${fmtInr(isOutward ? s.total_tax : s.eligible_itc)}</span></div>
                `;
            }

            const previewEl = document.getElementById('result-findings-preview');
            if (findings.length === 0) {
                previewEl.innerHTML = `<div class="result-finding-item"><span>No errors or mismatches detected in this document.</span><span class="status status-success">Ready for Draft 3B</span></div>`;
            } else {
                const topItems = findings.slice(0, 5).map(f => {
                    const cls = f.severity === 'error' ? 'is-error' : 'is-warning';
                    return `<div class="result-finding-item ${cls}"><span><strong>${f.invoice_no || '-'}</strong> &bull; ${f.party_name || ''} — ${f.description}</span><span class="tag tag-gray">${f.type}</span></div>`;
                }).join('');
                const moreNote = findings.length > 5 ? `<p class="report-meta" style="margin-bottom: 12px;">Showing 5 of ${findings.length} issues. Open Error Report for full details.</p>` : '';
                previewEl.innerHTML = `<div class="result-findings-list">${topItems}</div>${moreNote}`;
            }

            card.style.display = 'block';
            card.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        }

        async function handleFiles(files) {
            if(files.length > 0) {
                const formData = new FormData();
                for (let i = 0; i < files.length; i++) {
                    formData.append('files', files[i]);
                }
                
                const activeCName = document.getElementById('selected-client-name')?.textContent || 'TechCorp Solutions';
                const docTypeVal = document.getElementById('upload-doc-type')?.value || 'auto';
                formData.append('client_name', activeCName);
                formData.append('doc_type', docTypeVal);

                try {
                    const response = await authFetch('http://127.0.0.1:8000/upload', {
                        method: 'POST',
                        body: formData
                    });

                    if(!response.ok) {
                        const errPayload = await response.json().catch(() => ({}));
                        throw new Error(errPayload.detail || `Server Error: ${response.statusText}`);
                    }

                    const result = await response.json();
                    renderUploadResult(result);
                    loadDashboardData();
                } catch(err) {
                    console.error("Upload failed", err);
                    alert(`Upload failed: ${err.message}`);
                } finally {
                    fileInput.value = '';
                }
            }
        }
    }
});
