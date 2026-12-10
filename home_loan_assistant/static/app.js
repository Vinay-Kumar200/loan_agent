(function () {
  const state = {
    userRole: "Prospective Home Loan Applicant",
    activePage: "applicant",
    assessment: null,
    bootstrap: null,
    parsedPayslip: null,
  };

  function formatINR(val) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) return "N/A";
    const num = Number(val);
    const sign = num < 0 ? "-" : "";
    const intStr = String(Math.round(Math.abs(num)));
    if (intStr.length <= 3) return `${sign}₹${intStr}`;
    const lastThree = intStr.slice(-3);
    let rem = intStr.slice(0, -3);
    const parts = [];
    while (rem.length > 2) {
      parts.unshift(rem.slice(-2));
      rem = rem.slice(0, -2);
    }
    if (rem) parts.unshift(rem);
    return `${sign}₹${parts.join(",")},${lastThree}`;
  }

  function formatPct(val) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) return "N/A";
    return `${Number(val).toFixed(2)}%`;
  }

  function esc(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function statusPill(status, withinReq, eligible) {
    if (withinReq) return `<span class="pill pill-ok">${esc(status)}</span>`;
    if (eligible) return `<span class="pill pill-warn">${esc(status)}</span>`;
    return `<span class="pill pill-bad">${esc(status)}</span>`;
  }

  function switchPage(pageKey) {
    state.activePage = pageKey;
    document.querySelectorAll(".nav-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.page === pageKey);
    });
    document.querySelectorAll(".page").forEach((sec) => {
      sec.classList.toggle("active", sec.id === `page-${pageKey}`);
    });
    renderCurrentPage();
  }

  function updateSidebarStatus() {
    const el = document.getElementById("sidebarStatus");
    if (!state.assessment) {
      el.innerHTML = "<strong>Status:</strong> Awaiting applicant intake";
      return;
    }
    const a = state.assessment.applicant;
    el.innerHTML = `
      <strong>Applicant:</strong> ${esc(a.full_name)}<br/>
      <strong>Location:</strong> ${esc(a.city)} (${esc(a.pin_code)})<br/>
      <strong>Requested:</strong> ${formatINR(a.requested_loan_amount)}<br/>
      <strong>Ref:</strong> ${esc(state.assessment.reference_number)}
    `;
  }

  function gatherApplicantPayload() {
    const citySelect = document.getElementById("citySelect").value;
    const customCity = document.getElementById("customCity").value.trim();
    const resolvedCity = citySelect === "__other__" ? customCity : citySelect;
    return {
      full_name: document.getElementById("fullName").value.trim(),
      monthly_income: Number(document.getElementById("monthlyIncome").value || 0),
      existing_emi: Number(document.getElementById("existingEmi").value || 0),
      requested_loan_amount: Number(document.getElementById("requestedLoan").value || 0),
      employment_type: document.getElementById("employmentType").value,
      preferred_tenure_years: Number(document.getElementById("preferredTenure").value || 20),
      city: resolvedCity,
      pin_code: document.getElementById("pinCode").value.trim(),
      state: document.getElementById("stateInput").value.trim(),
      applicant_category: document.getElementById("applicantCategory").value,
      is_first_time_buyer: document.getElementById("isFirstTimeBuyer").checked,
      is_woman_applicant: document.getElementById("isWomanApplicant").checked,
      coapplicant_income: Number(document.getElementById("coIncome").value || 0),
      coapplicant_emi: Number(document.getElementById("coEmi").value || 0),
      property_value: Number(document.getElementById("propertyValue").value || 0) || null,
      carpet_area_sqm: Number(document.getElementById("carpetArea").value || 0) || null,
      include_coapplicant: document.getElementById("includeCoapplicant").checked,
      user_role: state.userRole,
      reference_number: state.assessment ? state.assessment.reference_number : "",
    };
  }

  async function autoInferState() {
    const citySelect = document.getElementById("citySelect").value;
    const customCity = document.getElementById("customCity").value.trim();
    const city = citySelect === "__other__" ? customCity : citySelect;
    const pin = document.getElementById("pinCode").value.trim();
    if (!city && pin.length < 6) return;
    const res = await fetch(`/api/infer-state?city=${encodeURIComponent(city)}&pin_code=${encodeURIComponent(pin)}`);
    if (res.ok) {
      const data = await res.json();
      if (data.state) document.getElementById("stateInput").value = data.state;
    }
  }

  function showPayslipReview(parsed) {
    state.parsedPayslip = parsed;
    const box = document.getElementById("payslipReviewBox");
    const alerts = document.getElementById("payslipAlerts");
    box.classList.remove("hidden");

    const parts = [];
    (parsed.ambiguities || []).forEach((a) => {
      parts.push(`<div class="alert alert-warn">Ambiguity detected: ${esc(a)}</div>`);
    });
    if ((parsed.missing_fields || []).length) {
      parts.push(`<div class="alert alert-info">Missing from text (not silently assumed): ${esc(parsed.missing_fields.join(", "))}</div>`);
    }
    if (!parts.length) {
      parts.push(`<div class="alert alert-ok">Payslip fields detected cleanly. Please confirm below.</div>`);
    }
    alerts.innerHTML = parts.join("");

    document.getElementById("confirmNetSalary").value = parsed.monthly_net_salary ?? "";
    document.getElementById("confirmExistingEmi").value = parsed.existing_emi ?? 0;
    document.getElementById("confirmRequestedLoan").value = parsed.requested_loan_amount ?? "";
    document.getElementById("confirmCity").value = parsed.city ?? "";
    document.getElementById("confirmPin").value = parsed.pin_code ?? "";
  }

  function applyExtractedFields() {
    const p = state.parsedPayslip || {};
    if (p.applicant_name) document.getElementById("fullName").value = p.applicant_name;
    const net = Number(document.getElementById("confirmNetSalary").value || 0);
    const emi = Number(document.getElementById("confirmExistingEmi").value || 0);
    const loan = Number(document.getElementById("confirmRequestedLoan").value || 0);
    const city = document.getElementById("confirmCity").value.trim();
    const pin = document.getElementById("confirmPin").value.trim();

    if (net > 0) document.getElementById("monthlyIncome").value = net;
    document.getElementById("existingEmi").value = emi;
    if (loan > 0) document.getElementById("requestedLoan").value = loan;
    if (p.employment_type) document.getElementById("employmentType").value = p.employment_type;
    if (p.preferred_tenure_years) {
      document.getElementById("preferredTenure").value = p.preferred_tenure_years;
      document.getElementById("tenureLabel").textContent = p.preferred_tenure_years;
    }
    if (city) {
      const select = document.getElementById("citySelect");
      const match = Array.from(select.options).find((o) => o.value.toLowerCase() === city.toLowerCase());
      if (match) {
        select.value = match.value;
        document.getElementById("customCity").value = "";
      } else {
        select.value = "__other__";
        document.getElementById("customCity").value = city;
      }
    }
    if (pin) document.getElementById("pinCode").value = pin;
    document.getElementById("payslipReviewBox").classList.add("hidden");
    autoInferState();
  }

  async function runAssessment(payload, goToDashboard = true) {
    const errEl = document.getElementById("formErrors");
    errEl.classList.add("hidden");
    const res = await fetch("/api/assess", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) {
      errEl.classList.remove("hidden");
      errEl.innerHTML = `<strong>Please fix validation errors:</strong><ul>${(data.errors || []).map((e) => `<li>${esc(e)}</li>`).join("")}</ul>`;
      return false;
    }
    state.assessment = data;
    updateSidebarStatus();
    if (goToDashboard) switchPage("dashboard");
    else renderCurrentPage();
    return true;
  }

  function missingAssessmentHTML() {
    return `
      <div class="card">
        <div class="alert alert-info">
          No applicant assessment has been run yet. Upload a payslip PDF, paste payslip text, or enter applicant details to run a live eligibility &amp; subsidy assessment.
        </div>
        <button type="button" class="btn btn-primary" onclick="window.__goApplicant()">Enter Applicant Details</button>
      </div>
    `;
  }
  window.__goApplicant = () => switchPage("applicant");

  function renderGroupedBarSVG(title, labels, seriesAName, seriesA, seriesBName, seriesB) {
    const width = 580;
    const height = 270;
    const padL = 68;
    const padR = 16;
    const padT = 36;
    const padB = 56;
    const plotW = width - padL - padR;
    const plotH = height - padT - padB;
    const maxVal = Math.max(1, ...seriesA, ...seriesB);
    const groupW = plotW / Math.max(1, labels.length);
    const barW = Math.min(24, groupW * 0.34);

    let bars = "";
    labels.forEach((lbl, i) => {
      const gx = padL + i * groupW + groupW / 2;
      const hA = (seriesA[i] / maxVal) * plotH;
      const hB = (seriesB[i] / maxVal) * plotH;
      bars += `<rect x="${gx - barW - 2}" y="${padT + plotH - hA}" width="${barW}" height="${hA}" fill="#13315C" rx="2"><title>${esc(seriesAName)}: ${formatINR(seriesA[i])}</title></rect>`;
      bars += `<rect x="${gx + 2}" y="${padT + plotH - hB}" width="${barW}" height="${hB}" fill="#94A3B8" rx="2"><title>${esc(seriesBName)}: ${formatINR(seriesB[i])}</title></rect>`;
      bars += `<text x="${gx}" y="${height - 28}" text-anchor="middle" font-size="10" fill="#334155">${esc(lbl.slice(0, 12))}</text>`;
    });

    return `
      <svg viewBox="0 0 ${width} ${height}" style="width:100%;height:auto;background:#fff;border:1px solid #DCE4EE;border-radius:8px;">
        <text x="${padL}" y="20" font-size="12" font-weight="700" fill="#0B1F3A">${esc(title)}</text>
        <rect x="${width - 240}" y="10" width="10" height="10" fill="#13315C"/><text x="${width - 226}" y="19" font-size="10" fill="#334155">${esc(seriesAName)}</text>
        <rect x="${width - 118}" y="10" width="10" height="10" fill="#94A3B8"/><text x="${width - 104}" y="19" font-size="10" fill="#334155">${esc(seriesBName)}</text>
        <line x1="${padL}" y1="${padT + plotH}" x2="${width - padR}" y2="${padT + plotH}" stroke="#CBD5E1"/>
        <text x="${padL - 6}" y="${padT + 8}" text-anchor="end" font-size="9" fill="#64748B">${formatINR(maxVal)}</text>
        <text x="${padL - 6}" y="${padT + plotH}" text-anchor="end" font-size="9" fill="#64748B">₹0</text>
        ${bars}
      </svg>
    `;
  }

  function renderDashboard() {
    const el = document.getElementById("dashboardContent");
    const sub = document.getElementById("dashboardSubtitle");
    sub.textContent = state.userRole === "Retail Branch Sales Executive"
      ? "Branch Executive Triage View — Rapid FOIR, lender fitment, and Tier-2 subsidy readiness."
      : "First-Time Buyer Dashboard — Clear indicative loan eligibility across lenders and state subsidies.";

    if (!state.assessment) {
      el.innerHTML = missingAssessmentHTML();
      return;
    }

    const d = state.assessment;
    const a = d.applicant;
    const elig = d.eligibility;
    const subs = d.subsidies;
    const co = d.coapplicant;
    const best = elig.best_lender;
    const range = elig.eligible_loan_range;
    const rangeLabel = range.max > 0 ? `${formatINR(range.min)} – ${formatINR(range.max)}` : "₹0 (Ineligible)";

    const warningsHtml = (d.validation.warnings || []).map((w) => `<div class="alert alert-warn">${esc(w)}</div>`).join("");
    const statusClass = elig.fully_eligible_count > 0 ? "alert-ok" : (elig.partially_eligible_count > 0 ? "alert-warn" : "alert-error");

    const bd = elig.emi_breakdown;
    const bdHtml = bd ? `
      <div class="card">
        <h3>Monthly EMI Breakdown (${esc(bd.lender_name)} — ${formatINR(bd.principal)})</h3>
        <div class="grid-4">
          <div class="kpi-card"><div class="kpi-label">Proposed Home Loan EMI</div><div class="kpi-value">${formatINR(bd.monthly_emi)}</div></div>
          <div class="kpi-card"><div class="kpi-label">Month-1 Principal / Interest</div><div class="kpi-value">${formatINR(bd.first_month_principal)} / ${formatINR(bd.first_month_interest)}</div></div>
          <div class="kpi-card"><div class="kpi-label">Total Monthly Obligations</div><div class="kpi-value">${formatINR(bd.total_monthly_obligations)}</div><div class="kpi-sub">Disposable surplus: ${formatINR(bd.remaining_monthly_surplus)}/mo</div></div>
          <div class="kpi-card"><div class="kpi-label">Total Interest Over Tenure</div><div class="kpi-value">${formatINR(bd.total_interest)}</div><div class="kpi-sub">Total repayment: ${formatINR(bd.total_payment)}</div></div>
        </div>
      </div>
    ` : "";

    const combosHtml = (co.needs_coapplicant_recommendation && (co.suggested_combinations || []).length) ? `
      <div class="mt-sm">
        <strong>Suggested Co-Applicant Income Combinations:</strong>
        <table class="data-table mt-sm">
          <thead><tr><th>Co-App Existing EMI</th><th>Suggested Co-App Income</th><th>Resulting Max Loan</th></tr></thead>
          <tbody>
            ${co.suggested_combinations.map((c) => `<tr><td>${formatINR(c.coapplicant_existing_emi)}</td><td>${formatINR(c.suggested_coapplicant_income)}</td><td>${formatINR(c.resulting_max_loan)}</td></tr>`).join("")}
          </tbody>
        </table>
      </div>
    ` : "";

    el.innerHTML = `
      ${warningsHtml}
      <div class="grid-4">
        <div class="kpi-card"><div class="kpi-label">Eligible Monthly Income</div><div class="kpi-value">${formatINR(d.effective_income)}</div><div class="kpi-sub">${d.include_coapplicant ? "Combined with co-applicant" : "Primary applicant only"}</div></div>
        <div class="kpi-card"><div class="kpi-label">Current FOIR</div><div class="kpi-value">${formatPct(d.current_foir_pct)}</div><div class="kpi-sub">Existing EMIs: ${formatINR(d.effective_existing_emi)}/mo</div></div>
        <div class="kpi-card"><div class="kpi-label">Eligible Loan Range</div><div class="kpi-value">${rangeLabel}</div><div class="kpi-sub">${best ? `Best: ${esc(best.lender_name)}` : "No qualifying lender"}</div></div>
        <div class="kpi-card"><div class="kpi-label">Estimated Subsidy</div><div class="kpi-value">${formatINR(subs.highest_estimated_subsidy)}</div><div class="kpi-sub">${subs.applicable_schemes.length} matching scheme(s)</div></div>
      </div>

      <div class="alert ${statusClass} mt-sm">${esc(elig.affordability_summary)} (Indicative assessment only — not a guaranteed loan approval.)</div>

      <div class="grid-2">
        <div class="card">
          <h3>1. Applicant Summary</h3>
          <table class="data-table">
            <tbody>
              <tr><td><strong>Applicant Name</strong></td><td>${esc(a.full_name)}</td></tr>
              <tr><td><strong>Employment Type</strong></td><td>${esc(a.employment_type)}</td></tr>
              <tr><td><strong>Primary Net Income</strong></td><td>${formatINR(a.monthly_income)}</td></tr>
              <tr><td><strong>Primary Existing EMIs</strong></td><td>${formatINR(a.existing_emi)}</td></tr>
              <tr><td><strong>Requested Loan</strong></td><td>${formatINR(a.requested_loan_amount)}</td></tr>
              <tr><td><strong>Preferred Tenure</strong></td><td>${a.preferred_tenure_years} Years</td></tr>
              <tr><td><strong>Property City &amp; PIN</strong></td><td>${esc(a.city)} (${esc(subs.effective_state)}) - ${esc(a.pin_code)}</td></tr>
              <tr><td><strong>Category / Buyer Tag</strong></td><td>${esc(a.applicant_category)} | First-time: ${a.is_first_time_buyer ? "Yes" : "No"}</td></tr>
            </tbody>
          </table>
        </div>

        <div class="card">
          <h3>2. Eligibility Decision Summary</h3>
          <table class="data-table">
            <tbody>
              <tr><td><strong>Current FOIR</strong></td><td>${formatPct(d.current_foir_pct)}</td></tr>
              <tr><td><strong>Max Allowable EMI (Best Lender)</strong></td><td>${best ? formatINR(best.max_allowable_emi) : "N/A"}</td></tr>
              <tr><td><strong>Requested Loan EMI (Best Lender)</strong></td><td>${best ? formatINR(best.requested_loan_emi) : "N/A"}</td></tr>
              <tr><td><strong>Eligible Loan Range</strong></td><td>${rangeLabel}</td></tr>
              <tr><td><strong>Highest Eligible Loan</strong></td><td>${formatINR(elig.highest_eligible_loan)}</td></tr>
              <tr><td><strong>Best Capacity Lender</strong></td><td>${best ? esc(best.lender_name) : "None"}</td></tr>
              <tr><td><strong>Recommended Tenure</strong></td><td>${best ? `${best.recommended_tenure_years} Years` : "N/A"}</td></tr>
              <tr><td><strong>Potential Subsidy Estimate</strong></td><td>${formatINR(subs.highest_estimated_subsidy)}</td></tr>
            </tbody>
          </table>
        </div>
      </div>

      ${bdHtml}

      <div class="card">
        <h3>3. Lender Comparison Snapshot</h3>
        <div style="overflow-x:auto;">
          <table class="data-table">
            <thead>
              <tr><th>Lender</th><th>Rate</th><th>Max Eligible Loan</th><th>Req. Loan EMI</th><th>Proj. FOIR (Req.)</th><th>Status</th></tr>
            </thead>
            <tbody>
              ${elig.results.map((r) => `
                <tr>
                  <td>${esc(r.lender_name)}</td>
                  <td>${r.interest_rate.toFixed(2)}%</td>
                  <td>${formatINR(r.max_eligible_loan)}</td>
                  <td>${formatINR(r.requested_loan_emi)}</td>
                  <td>${formatPct(r.projected_foir_requested_pct)}</td>
                  <td>${statusPill(r.status, r.within_requested_eligibility, r.eligible_for_lender)}</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      </div>

      <div class="grid-2">
        <div class="card">
          <h3>4. Subsidy Assessment Snapshot</h3>
          ${subs.applicable_schemes.length
            ? subs.applicable_schemes.map((s) => `<div class="alert alert-info"><strong>${esc(s.scheme_name)}</strong> — Est. up to <strong>${formatINR(s.max_subsidy_amount)}</strong> (${esc(s.state)})</div>`).join("")
            : `<div class="alert alert-warn">No configured housing subsidy schemes matched this profile.</div>`}
          ${subs.all_missing_information.length ? `<p class="muted"><strong>Missing to confirm:</strong> ${esc(subs.all_missing_information.join("; "))}</p>` : ""}
        </div>

        <div class="card">
          <h3>5. Recommended Next Steps</h3>
          <ul>${elig.recommended_next_steps.map((s) => `<li>${esc(s)}</li>`).join("")}</ul>
          ${combosHtml}
        </div>
      </div>
    `;
  }

  function renderCalculator() {
    const el = document.getElementById("calculatorContent");
    if (!state.assessment) {
      el.innerHTML = missingAssessmentHTML();
      return;
    }
    const results = state.assessment.eligibility.results;
    const idx = Math.min(Number(el.dataset.selectedIdx || 0), results.length - 1);
    const r = results[idx];

    el.innerHTML = `
      <div class="card">
        <label class="field-label" for="calcLenderSelect">Select Lender to Inspect Calculation Breakdown</label>
        <select id="calcLenderSelect" class="input-control">
          ${results.map((item, i) => `<option value="${i}" ${i === idx ? "selected" : ""}>${esc(item.lender_name)}</option>`).join("")}
        </select>

        <div class="grid-4 mt-md">
          <div class="kpi-card"><div class="kpi-label">Eligible Income Used</div><div class="kpi-value">${formatINR(r.eligible_income_used)}</div><div class="kpi-sub">Max FOIR: ${r.max_foir.toFixed(0)}%</div></div>
          <div class="kpi-card"><div class="kpi-label">Max Allowable EMI</div><div class="kpi-value">${formatINR(r.max_allowable_emi)}</div><div class="kpi-sub">Existing EMI: ${formatINR(r.existing_emi_used)}</div></div>
          <div class="kpi-card"><div class="kpi-label">Max Eligible Loan</div><div class="kpi-value">${formatINR(r.max_eligible_loan)}</div><div class="kpi-sub">Cap: ${formatINR(r.max_lender_cap)}</div></div>
          <div class="kpi-card"><div class="kpi-label">Requested Loan EMI</div><div class="kpi-value">${formatINR(r.requested_loan_emi)}</div><div class="kpi-sub">${r.interest_rate.toFixed(2)}% for ${r.recommended_tenure_years} yrs</div></div>
        </div>

        <div class="alert ${r.within_requested_eligibility ? "alert-ok" : (r.max_allowable_emi <= 0 ? "alert-error" : "alert-warn")} mt-md">
          ${r.max_allowable_emi <= 0
            ? `Applicant does not meet EMI eligibility for ${esc(r.lender_name)}: available EMI capacity is ${formatINR(r.max_allowable_emi)}.`
            : (r.within_requested_eligibility
              ? `Requested loan of ${formatINR(r.requested_loan_amount)} fits within eligibility (${formatINR(r.max_eligible_loan)}).`
              : `Requested loan exceeds calculated eligibility by ${formatINR(r.shortfall_amount)}.`)}
        </div>

        <h3>Calculation Audit Trail</h3>
        <ul>${r.reasons.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
      </div>

      <div class="card">
        <h3>Monthly EMI Breakdown</h3>
        <table class="data-table">
          <thead><tr><th>Scenario</th><th>Monthly EMI</th><th>Month-1 Principal</th><th>Month-1 Interest</th><th>Total Obligations</th><th>Total Interest</th><th>Total Repayment</th></tr></thead>
          <tbody>
            <tr>
              <td>Requested (${formatINR(r.requested_loan_amount)})</td>
              <td>${formatINR(r.requested_breakdown.monthly_emi)}</td>
              <td>${formatINR(r.requested_breakdown.first_month_principal)}</td>
              <td>${formatINR(r.requested_breakdown.first_month_interest)}</td>
              <td>${formatINR(r.existing_emi_used + r.requested_breakdown.monthly_emi)}</td>
              <td>${formatINR(r.requested_breakdown.total_interest)}</td>
              <td>${formatINR(r.requested_breakdown.total_payment)}</td>
            </tr>
            <tr>
              <td>Max Eligible (${formatINR(r.max_eligible_loan)})</td>
              <td>${formatINR(r.eligible_breakdown.monthly_emi)}</td>
              <td>${formatINR(r.eligible_breakdown.first_month_principal)}</td>
              <td>${formatINR(r.eligible_breakdown.first_month_interest)}</td>
              <td>${formatINR(r.existing_emi_used + r.eligible_breakdown.monthly_emi)}</td>
              <td>${formatINR(r.eligible_breakdown.total_interest)}</td>
              <td>${formatINR(r.eligible_breakdown.total_payment)}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="card">
        <h3>Tenure Sensitivity Analysis</h3>
        <table class="data-table">
          <thead><tr><th>Tenure (Years)</th><th>Max Eligible Loan</th><th>Requested Loan EMI</th><th>Fits Requested Loan?</th></tr></thead>
          <tbody>
            ${r.tenure_sensitivity.map((t) => `<tr><td>${t.tenure_years}</td><td>${formatINR(t.max_eligible_loan)}</td><td>${formatINR(t.requested_loan_emi)}</td><td>${t.fits_requested ? "Yes" : "No"}</td></tr>`).join("")}
          </tbody>
        </table>
      </div>
    `;

    document.getElementById("calcLenderSelect").addEventListener("change", (ev) => {
      el.dataset.selectedIdx = ev.target.value;
      renderCalculator();
    });
  }

  function renderComparison() {
    const el = document.getElementById("comparisonContent");
    if (!state.assessment) {
      el.innerHTML = missingAssessmentHTML();
      return;
    }
    const d = state.assessment;
    const results = d.eligibility.results;
    const labels = results.map((r) => r.lender_name.split(" ")[0]);

    el.innerHTML = `
      <div class="card">
        ${d.applicant.coapplicant_income > 0 ? `
          <div class="mb-sm">
            <label><input type="checkbox" id="toggleCoappCompare" ${d.include_coapplicant ? "checked" : ""} /> Combine Co-Applicant Income (for lenders that allow it)</label>
          </div>
        ` : ""}
        <div style="overflow-x:auto;">
          <table class="data-table">
            <thead>
              <tr><th>Lender</th><th>Rate</th><th>Max FOIR</th><th>Max Eligible Loan</th><th>Shortfall</th><th>EMI (Req.)</th><th>EMI (Max)</th><th>Rec. Tenure</th><th>Proj. FOIR</th><th>Status</th></tr>
            </thead>
            <tbody>
              ${results.map((r) => `
                <tr>
                  <td>${esc(r.lender_name)}</td>
                  <td>${r.interest_rate.toFixed(2)}%</td>
                  <td>${r.max_foir.toFixed(0)}%</td>
                  <td>${formatINR(r.max_eligible_loan)}</td>
                  <td>${r.shortfall_amount > 0 ? formatINR(r.shortfall_amount) : "₹0"}</td>
                  <td>${formatINR(r.requested_loan_emi)}</td>
                  <td>${formatINR(r.max_eligible_loan_emi)}</td>
                  <td>${r.recommended_tenure_years} yrs</td>
                  <td>${formatPct(r.projected_foir_requested_pct)}</td>
                  <td>${statusPill(r.status, r.within_requested_eligibility, r.eligible_for_lender)}</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      </div>

      <div class="grid-2">
        <div class="card chart-wrap">
          ${renderGroupedBarSVG("Maximum Eligible vs. Requested Loan (INR)", labels, "Max Eligible", results.map((r) => r.max_eligible_loan), "Requested", results.map((r) => r.requested_loan_amount))}
        </div>
        <div class="card chart-wrap">
          ${renderGroupedBarSVG("Requested Loan EMI vs. Max Allowable EMI (INR)", labels, "Max Allowable", results.map((r) => Math.max(0, r.max_allowable_emi)), "Requested EMI", results.map((r) => r.requested_loan_emi))}
        </div>
      </div>

      <div class="card">
        <h3>Detailed Lender Explanations &amp; Policy Conditions</h3>
        ${results.map((r) => `
          <details class="expander">
            <summary>${esc(r.lender_name)} — ${esc(r.status)} (Max: ${formatINR(r.max_eligible_loan)})</summary>
            <p class="mt-sm"><strong>Co-Applicant Income Allowed:</strong> ${r.allows_coapplicant ? "Yes" : "No (Primary only)"} | <strong>Supported Employment:</strong> ${esc(r.supported_employment.join(", "))}</p>
            <ul>${r.reasons.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
            ${r.other_conditions.length ? `<p><strong>Policy Conditions:</strong></p><ul>${r.other_conditions.map((c) => `<li>${esc(c)}</li>`).join("")}</ul>` : ""}
          </details>
        `).join("")}
      </div>
    `;

    const toggle = document.getElementById("toggleCoappCompare");
    if (toggle) {
      toggle.addEventListener("change", () => {
        document.getElementById("includeCoapplicant").checked = toggle.checked;
        runAssessment({ ...d.applicant, include_coapplicant: toggle.checked, reference_number: d.reference_number, user_role: state.userRole }, false);
      });
    }
  }

  function renderSubsidy() {
    const el = document.getElementById("subsidyContent");
    if (!state.assessment) {
      el.innerHTML = missingAssessmentHTML();
      return;
    }
    const subs = state.assessment.subsidies;
    const a = state.assessment.applicant;
    if (subs.location_error) {
      el.innerHTML = `<div class="alert alert-error">${esc(subs.location_error)}</div>`;
      return;
    }

    el.innerHTML = `
      <div class="grid-3">
        <div class="kpi-card"><div class="kpi-label">Resolved State</div><div class="kpi-value">${esc(subs.effective_state)}</div><div class="kpi-sub">City: ${esc(a.city)} | PIN: ${esc(a.pin_code)}</div></div>
        <div class="kpi-card"><div class="kpi-label">Potentially Applicable</div><div class="kpi-value">${subs.applicable_schemes.length}</div><div class="kpi-sub">Matching housing schemes</div></div>
        <div class="kpi-card"><div class="kpi-label">Highest Est. Subsidy</div><div class="kpi-value">${formatINR(subs.highest_estimated_subsidy)}</div><div class="kpi-sub">Subject to portal verification</div></div>
      </div>

      <div class="card mt-md">
        <h3>Potentially Applicable Housing Schemes</h3>
        ${subs.applicable_schemes.length
          ? subs.applicable_schemes.map((s) => `
            <div class="card">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:1rem;flex-wrap:wrap;">
                <div><strong>${esc(s.scheme_name)}</strong><div class="muted">State: ${esc(s.state)} | Validity: ${esc(s.validity)} | ${esc(s.income_description)}</div></div>
                <div class="kpi-value">${formatINR(s.max_subsidy_amount)}</div>
              </div>
              <ul class="mt-sm">${s.met_conditions.map((c) => `<li>${esc(c)}</li>`).join("")}</ul>
              ${s.missing_information.length ? `<div class="alert alert-warn"><strong>Missing Information to Confirm:</strong> ${esc(s.missing_information.join("; "))}</div>` : ""}
              <details class="expander"><summary>Required Documents Checklist</summary><ul>${s.required_documents.map((doc) => `<li>${esc(doc)}</li>`).join("")}</ul></details>
            </div>
          `).join("")
          : `<div class="alert alert-info">No configured housing subsidy schemes matched the entered city, PIN code, income, and category.</div>`}
      </div>

      <div class="card">
        <h3>Non-Applicable Schemes &amp; Reasons</h3>
        ${subs.not_applicable_schemes.map((s) => `
          <details class="expander">
            <summary>${esc(s.scheme_name)} (${esc(s.state)}) — Not Applicable</summary>
            <ul>${s.rejection_reasons.map((r) => `<li>${esc(r)}</li>`).join("")}</ul>
          </details>
        `).join("")}
      </div>
    `;
  }

  async function renderCoapplicant() {
    const el = document.getElementById("coapplicantContent");
    if (!state.assessment) {
      el.innerHTML = missingAssessmentHTML();
      return;
    }
    const baseApp = state.assessment.applicant;
    const simIncome = Number(el.dataset.simIncome ?? (baseApp.coapplicant_income || 30000));
    const simEmi = Number(el.dataset.simEmi ?? (baseApp.coapplicant_emi || 0));

    const res = await fetch("/api/coapplicant", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...baseApp, coapplicant_income: simIncome, coapplicant_emi: simEmi }),
    });
    const co = await res.json();

    el.innerHTML = `
      <div class="card">
        <h3>Interactive Co-Applicant Simulator</h3>
        <div class="grid-3">
          <div>
            <label class="field-label" for="simCoIncome">Co-Applicant Monthly Net Income (INR)</label>
            <input type="number" id="simCoIncome" class="input-control" min="0" step="2500" value="${simIncome}" />
          </div>
          <div>
            <label class="field-label" for="simCoEmi">Co-Applicant Existing EMIs (INR)</label>
            <input type="number" id="simCoEmi" class="input-control" min="0" step="1000" value="${simEmi}" />
          </div>
          <div style="display:flex;align-items:flex-end;gap:0.5rem;">
            <button type="button" id="runCoSimBtn" class="btn btn-outline">Simulate</button>
            <button type="button" id="saveCoSimBtn" class="btn btn-primary">Save to Profile</button>
          </div>
        </div>
        <div class="alert alert-info mt-md">${esc(co.coapplicant_requirement_notice)}</div>

        <div class="grid-3">
          <div class="kpi-card"><div class="kpi-label">Best Loan (Primary Only)</div><div class="kpi-value">${formatINR(co.best_before_loan)}</div></div>
          <div class="kpi-card"><div class="kpi-label">Best Loan (With Co-Applicant)</div><div class="kpi-value">${formatINR(co.best_after_loan)}</div></div>
          <div class="kpi-card"><div class="kpi-label">Additional Loan Capacity</div><div class="kpi-value">${formatINR(co.max_additional_capacity)}</div></div>
        </div>
      </div>

      ${(co.suggested_combinations || []).length ? `
        <div class="card">
          <h3>Suggested Co-Applicant Income Combinations (When Primary Falls Short)</h3>
          <table class="data-table">
            <thead><tr><th>Co-Applicant Existing EMI</th><th>Min. Suggested Co-Applicant Income</th><th>Qualifying Lender Example</th><th>Qualifying Lenders</th><th>Resulting Max Loan</th></tr></thead>
            <tbody>
              ${co.suggested_combinations.map((c) => `<tr><td>${formatINR(c.coapplicant_existing_emi)}</td><td>${formatINR(c.suggested_coapplicant_income)}</td><td>${esc(c.qualifying_lender_example)}</td><td>${c.qualifying_lender_count}</td><td>${formatINR(c.resulting_max_loan)}</td></tr>`).join("")}
            </tbody>
          </table>
        </div>
      ` : ""}

      <div class="card">
        <h3>Per-Lender Before vs. After Capacity</h3>
        <div style="overflow-x:auto;">
          <table class="data-table">
            <thead><tr><th>Lender</th><th>Allows Co-App?</th><th>Before</th><th>After</th><th>Additional Capacity</th><th>FOIR Before → After</th><th>Status After</th><th>Min. Co-App Income</th></tr></thead>
            <tbody>
              ${co.comparisons.map((r) => `
                <tr>
                  <td>${esc(r.lender_name)}</td>
                  <td>${r.allows_coapplicant ? "Yes" : "No"}</td>
                  <td>${formatINR(r.before_max_loan)}</td>
                  <td>${formatINR(r.after_max_loan)}</td>
                  <td>${formatINR(r.additional_capacity)}</td>
                  <td>${r.before_foir_pct.toFixed(1)}% → ${r.after_foir_pct.toFixed(1)}%</td>
                  <td>${esc(r.after_status)}</td>
                  <td>${r.recommended_min_coapplicant_income !== null ? formatINR(r.recommended_min_coapplicant_income) : "N/A"}</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      </div>
    `;

    document.getElementById("runCoSimBtn").addEventListener("click", () => {
      el.dataset.simIncome = document.getElementById("simCoIncome").value;
      el.dataset.simEmi = document.getElementById("simCoEmi").value;
      renderCoapplicant();
    });

    document.getElementById("saveCoSimBtn").addEventListener("click", async () => {
      const inc = Number(document.getElementById("simCoIncome").value || 0);
      const emi = Number(document.getElementById("simCoEmi").value || 0);
      document.getElementById("coIncome").value = inc;
      document.getElementById("coEmi").value = emi;
      document.getElementById("includeCoapplicant").checked = inc > 0;
      el.dataset.simIncome = inc;
      el.dataset.simEmi = emi;
      await runAssessment({ ...baseApp, coapplicant_income: inc, coapplicant_emi: emi, include_coapplicant: inc > 0, reference_number: state.assessment.reference_number, user_role: state.userRole }, false);
    });
  }

  function renderReports() {
    const el = document.getElementById("reportsContent");
    if (!state.assessment) {
      el.innerHTML = missingAssessmentHTML();
      return;
    }
    const d = state.assessment;
    el.innerHTML = `
      <div class="card">
        <p><strong>Application Reference Number:</strong> <code>${esc(d.reference_number)}</code></p>
        <p><strong>Prepared For Role:</strong> ${esc(state.userRole)}</p>
        <button type="button" id="downloadPdfBtn" class="btn btn-primary btn-full">Download PDF Readiness Report</button>
        <div class="grid-2 mt-md">
          <ul>
            <li>Application Reference Number &amp; Timestamp</li>
            <li>Applicant Summary &amp; Property PIN Location</li>
            <li>Individual / Combined FOIR Assessment &amp; Monthly EMI Breakdown</li>
            <li>Lender Comparison Table &amp; Recommended Tenure</li>
          </ul>
          <ul>
            <li>State Housing Subsidy Matches</li>
            <li>Missing Information &amp; Required Document Checklist</li>
            <li>Co-Applicant Impact Assessment (where applicable)</li>
            <li>Recommended Next Steps &amp; Regulatory Disclaimer</li>
          </ul>
        </div>
      </div>
    `;

    document.getElementById("downloadPdfBtn").addEventListener("click", async () => {
      const res = await fetch("/api/report.pdf", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ...d.applicant,
          include_coapplicant: d.include_coapplicant,
          reference_number: d.reference_number,
          user_role: state.userRole,
        }),
      });
      if (!res.ok) return;
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `${d.reference_number}_Home_Loan_Readiness_Report.pdf`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    });
  }

  async function renderRulesManager() {
    const el = document.getElementById("rulesContent");
    const res = await fetch("/api/bootstrap");
    state.bootstrap = await res.json();
    const lenders = state.bootstrap.lenders;
    const subsidies = state.bootstrap.subsidies;

    const lIdx = Math.min(Number(el.dataset.lenderIdx || 0), lenders.length - 1);
    const sIdx = Math.min(Number(el.dataset.subsidyIdx || 0), subsidies.length - 1);
    const l = lenders[lIdx];
    const s = subsidies[sIdx];

    el.innerHTML = `
      <div class="card">
        <h3>Edit Lender Underwriting Rule</h3>
        <div id="lenderSaveMsg"></div>
        <label class="field-label" for="ruleLenderSelect">Select Lender</label>
        <select id="ruleLenderSelect" class="input-control">
          ${lenders.map((item, i) => `<option value="${i}" ${i === lIdx ? "selected" : ""}>${esc(item.name)}</option>`).join("")}
        </select>

        <div class="grid-3 mt-sm">
          <div><label class="field-label">Lender Name</label><input id="rlName" class="input-control" value="${esc(l.name)}" /></div>
          <div><label class="field-label">Interest Rate (%)</label><input id="rlRate" type="number" step="0.05" class="input-control" value="${l.interest_rate}" /></div>
          <div><label class="field-label">Max FOIR (%)</label><input id="rlFoir" type="number" step="1" class="input-control" value="${l.max_foir}" /></div>
          <div><label class="field-label">Min Income (INR)</label><input id="rlMinInc" type="number" step="1000" class="input-control" value="${l.min_income}" /></div>
          <div><label class="field-label">Max Loan Cap (INR)</label><input id="rlMaxLoan" type="number" step="100000" class="input-control" value="${l.max_loan_amount}" /></div>
          <div><label class="field-label">Min / Max Tenure (yrs)</label><div style="display:flex;gap:0.5rem;"><input id="rlMinT" type="number" class="input-control" value="${l.min_tenure_years}" /><input id="rlMaxT" type="number" class="input-control" value="${l.max_tenure_years}" /></div></div>
        </div>
        <div class="checkbox-row mt-sm">
          <label><input type="checkbox" id="rlCoapp" ${l.allows_coapplicant ? "checked" : ""} /> Allows Co-Applicant Income</label>
          <label><input type="checkbox" id="rlEmpSal" ${l.employment_types.includes("Salaried") ? "checked" : ""} /> Salaried</label>
          <label><input type="checkbox" id="rlEmpSelf" ${l.employment_types.includes("Self-employed") ? "checked" : ""} /> Self-employed</label>
        </div>
        <button type="button" id="saveLenderRuleBtn" class="btn btn-primary mt-sm">Save Lender Rule</button>
      </div>

      <div class="card">
        <h3>Edit State Housing Subsidy Rule</h3>
        <div id="subsidySaveMsg"></div>
        <label class="field-label" for="ruleSubsidySelect">Select Scheme</label>
        <select id="ruleSubsidySelect" class="input-control">
          ${subsidies.map((item, i) => `<option value="${i}" ${i === sIdx ? "selected" : ""}>${esc(item.scheme_name)}</option>`).join("")}
        </select>
        <div class="grid-3 mt-sm">
          <div><label class="field-label">Scheme Name</label><input id="rsName" class="input-control" value="${esc(s.scheme_name)}" /></div>
          <div><label class="field-label">State</label><input id="rsState" class="input-control" value="${esc(s.state)}" /></div>
          <div><label class="field-label">Max Subsidy (INR)</label><input id="rsMaxAmt" type="number" step="10000" class="input-control" value="${s.max_subsidy_amount}" /></div>
          <div><label class="field-label">Min Income (INR)</label><input id="rsMinInc" type="number" step="1000" class="input-control" value="${s.income_limits.min_monthly_income || 0}" /></div>
          <div><label class="field-label">Max Income (INR)</label><input id="rsMaxInc" type="number" step="5000" class="input-control" value="${s.income_limits.max_monthly_income || 100000}" /></div>
          <div><label class="field-label">PIN Prefixes (comma-separated)</label><input id="rsPrefixes" class="input-control" value="${esc((s.eligible_pin_prefixes || []).join(","))}" /></div>
        </div>
        <button type="button" id="saveSubsidyRuleBtn" class="btn btn-primary mt-sm">Save Subsidy Rule</button>
      </div>
    `;

    document.getElementById("ruleLenderSelect").addEventListener("change", (ev) => {
      el.dataset.lenderIdx = ev.target.value;
      renderRulesManager();
    });
    document.getElementById("ruleSubsidySelect").addEventListener("change", (ev) => {
      el.dataset.subsidyIdx = ev.target.value;
      renderRulesManager();
    });

    document.getElementById("saveLenderRuleBtn").addEventListener("click", async () => {
      const emp = [];
      if (document.getElementById("rlEmpSal").checked) emp.push("Salaried");
      if (document.getElementById("rlEmpSelf").checked) emp.push("Self-employed");
      const resp = await fetch("/api/rules/lenders", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          id: l.id,
          name: document.getElementById("rlName").value,
          interest_rate: Number(document.getElementById("rlRate").value),
          max_foir: Number(document.getElementById("rlFoir").value),
          min_income: Number(document.getElementById("rlMinInc").value),
          max_loan_amount: Number(document.getElementById("rlMaxLoan").value),
          min_tenure_years: Number(document.getElementById("rlMinT").value),
          max_tenure_years: Number(document.getElementById("rlMaxT").value),
          allows_coapplicant: document.getElementById("rlCoapp").checked,
          employment_types: emp,
        }),
      });
      const out = await resp.json();
      document.getElementById("lenderSaveMsg").innerHTML = resp.ok
        ? `<div class="alert alert-ok">Lender rule saved successfully.</div>`
        : `<div class="alert alert-error">${esc(out.error)}</div>`;
    });

    document.getElementById("saveSubsidyRuleBtn").addEventListener("click", async () => {
      const resp = await fetch("/api/rules/subsidies", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          scheme_id: s.scheme_id,
          scheme_name: document.getElementById("rsName").value,
          state: document.getElementById("rsState").value,
          max_subsidy_amount: Number(document.getElementById("rsMaxAmt").value),
          min_monthly_income: Number(document.getElementById("rsMinInc").value),
          max_monthly_income: Number(document.getElementById("rsMaxInc").value),
          eligible_pin_prefixes: document.getElementById("rsPrefixes").value,
        }),
      });
      const out = await resp.json();
      document.getElementById("subsidySaveMsg").innerHTML = resp.ok
        ? `<div class="alert alert-ok">Subsidy rule saved successfully.</div>`
        : `<div class="alert alert-error">${esc(out.error)}</div>`;
    });
  }

  function renderCurrentPage() {
    if (state.activePage === "dashboard") renderDashboard();
    else if (state.activePage === "calculator") renderCalculator();
    else if (state.activePage === "comparison") renderComparison();
    else if (state.activePage === "subsidy") renderSubsidy();
    else if (state.activePage === "coapplicant") renderCoapplicant();
    else if (state.activePage === "reports") renderReports();
    else if (state.activePage === "rules") renderRulesManager();
  }

  // Event bindings
  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchPage(btn.dataset.page));
  });

  document.querySelectorAll('input[name="userRole"]').forEach((r) => {
    r.addEventListener("change", () => {
      state.userRole = r.value;
      if (state.activePage === "dashboard") renderDashboard();
    });
  });

  document.getElementById("preferredTenure").addEventListener("input", (ev) => {
    document.getElementById("tenureLabel").textContent = ev.target.value;
  });

  document.getElementById("citySelect").addEventListener("change", autoInferState);
  document.getElementById("pinCode").addEventListener("blur", autoInferState);

  document.getElementById("extractPdfBtn").addEventListener("click", async () => {
    const fileInput = document.getElementById("payslipPdf");
    if (!fileInput.files || !fileInput.files.length) {
      alert("Please choose a PDF file first.");
      return;
    }
    const fd = new FormData();
    fd.append("file", fileInput.files[0]);
    const res = await fetch("/api/parse-payslip", { method: "POST", body: fd });
    const data = await res.json();
    if (!res.ok) {
      alert(data.error || "Failed to extract text from PDF.");
      return;
    }
    document.getElementById("payslipText").value = data.extracted_text || "";
    showPayslipReview(data);
  });

  document.getElementById("extractTextBtn").addEventListener("click", async () => {
    const text = document.getElementById("payslipText").value;
    const res = await fetch("/api/parse-payslip", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    const data = await res.json();
    showPayslipReview(data);
  });

  document.getElementById("applyExtractedBtn").addEventListener("click", applyExtractedFields);

  document.getElementById("applicantForm").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const payload = gatherApplicantPayload();
    await runAssessment(payload, true);
  });

  document.getElementById("resetBtn").addEventListener("click", () => {
    state.assessment = null;
    state.parsedPayslip = null;
    document.getElementById("applicantForm").reset();
    document.getElementById("tenureLabel").textContent = "20";
    document.getElementById("payslipText").value = "";
    document.getElementById("payslipReviewBox").classList.add("hidden");
    document.getElementById("formErrors").classList.add("hidden");
    updateSidebarStatus();
    switchPage("applicant");
  });
})();
