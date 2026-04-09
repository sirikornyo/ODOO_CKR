
//                                 
document.addEventListener("DOMContentLoaded", function () {
    const dataDiv = document.getElementById('price_adjustment_data');
    if (dataDiv) {
        try {
            window.typesList = JSON.parse(dataDiv.dataset.typesList || '[]');
            window.defaultSubsidiary = dataDiv.dataset.defaultSubsidiary;
            window.existingLines = JSON.parse(dataDiv.dataset.existingLines || '[]');
            window.vendorsList = JSON.parse(dataDiv.dataset.vendors || '[]');
        } catch (e) {
            console.error("Error parsing data:", e);
        }
    }

    onSubsidiaryChange();

    if (window.existingLines && window.existingLines.length > 0) {
        window.existingLines.forEach(l => addAdjustmentRow(l));
    } else {
        addAdjustmentRow();
    }
});

window.onSubsidiaryChange = function () {
    const select = document.getElementById('subsidiary');
    const selectedOption = select.options[select.selectedIndex];
    const companyId = selectedOption.getAttribute('data-id');
    const logoImg = document.getElementById('company_logo');
    logoImg.src = "/web/image?model=res.company&field=logo&id=" + companyId;

    // Update all row prices for new subsidiary
    document.querySelectorAll('.entry-row').forEach(row => {
        updateRowPrice(row.dataset.index);
    });
};

window.rowCount = 0;

window.addAdjustmentRow = function (preset) {
    window.rowCount++;
    const index = window.rowCount;
    const container = document.getElementById('adjustmentContainer');

    const div = document.createElement('div');
    div.className = 'entry-row';
    div.id = 'row_' + index;
    div.dataset.index = index;

    let html = `
                        <div class="btn-remove-row" onclick="removeRow(${index})"><i class="fa fa-times"></i></div>
                        <div class="row g-3">
                            <!-- Left: Settings -->
                            <div class="col-lg-5 settings-pane">
                                <div class="row g-2 mb-2">
                                    <div class="col-md-6">
                                        <label class="small fw-bold text-muted">\u0e15\u0e32\u0e23\u0e32\u0e07</label>
                                        <select id="main_group_ui_${index}" class="form-select form-select-sm" onchange="onRowHierarchyChange(${index})" translate="no">
                                            <option value="rai_normal">\u0e0a\u0e32\u0e27\u0e44\u0e23\u0e48</option>
                                            <option value="rai_special">\u0e0a\u0e32\u0e27\u0e44\u0e23\u0e48\u0e1e\u0e34\u0e40\u0e28\u0e29</option>
                                            <option value="rai_total">\u0e0a\u0e32\u0e27\u0e44\u0e23\u0e48\u0e23\u0e27\u0e21</option>
                                            <option value="lan_normal">\u0e25\u0e32\u0e19\u0e21\u0e31\u0e19</option>
                                            <option value="lan_special">\u0e25\u0e32\u0e19\u0e21\u0e31\u0e19\u0e1e\u0e34\u0e40\u0e28\u0e29</option>
                                            <option value="lan_total">\u0e25\u0e32\u0e19\u0e21\u0e31\u0e19(\u0e23\u0e27\u0e21)</option>
                                        </select>
                                        <input type="hidden" name="major_group_${index}" id="hid_mg_${index}"/>
                                    </div>
                                    <div class="col-md-6">
                                        <label class="small fw-bold text-muted">ประเภท</label>
                                        <select id="ui_category_${index}" class="form-select form-select-sm" onchange="onRowHierarchyChange(${index})" translate="no">
                                        </select>
                                        <input type="hidden" name="table_category_${index}" id="hid_tc_${index}"/>
                                        <input type="hidden" name="sub_condition_${index}" id="hid_sc_${index}"/>
                                    </div>
                                </div>
                                <div class="row g-2 mb-2">
                                    <div class="col-md-12">
                                        <label class="small fw-bold text-muted">ผู้ขายที่มีผล</label>
                                        <select name="target_type_${index}" class="form-select form-select-sm" onchange="onRowTargetingChange(${index})">
                                            <option value="all" ${preset && preset.target_type === 'all' ? 'selected' : ''}>ผู้ขายทั้งหมด (All)</option>
                                            <option value="individual" ${preset && preset.target_type === 'individual' ? 'selected' : ''}>ระบุชื่อผู้ขาย (Specific)</option>
                                        </select>
                                    </div>
                                </div>
                                <div class="mb-2 d-none" id="div_vendor_${index}">
                                    <label class="small fw-bold text-muted">ระบุผู้ขาย (ระบุในช่องค้นหาเพื่อเลือก)</label>
                                    <input type="text" id="ven_search_${index}" class="form-control form-control-sm mb-1" placeholder="ค้นหาชื่อผู้ขาย..." onkeyup="filterVendors(this, ${index}, 'ven')"/>
                                    <div id="sel_ven_${index}" class="form-control form-control-sm overflow-auto" style="height: 150px; background: white;">
                                        ${(() => {
            const groups = {};
            window.vendorsList.forEach(v => {
                const g = v.sub_condition_display || "ทั่วไป (General)";
                if (!groups[g]) groups[g] = [];
                groups[g].push(v);
            });
            return Object.keys(groups).sort((a, b) => (a === "ปกติ (Normal)" ? -1 : (b === "ปกติ (Normal)" ? 1 : a.localeCompare(b)))).map(gname => `
                                                <div class="vendor-group-wrapper">
                                                    <div class="vendor-group-header small fw-bold text-primary mt-2 mb-1 border-bottom bg-light px-2 py-1" style="font-size: 0.75rem;">
                                                        <i class="fa fa-folder-open-o me-1"></i> ${gname}
                                                    </div>
                                                    ${groups[gname].map(v => `
                                                        <div class="form-check vendor-item mx-2 py-1" data-vsub="${v.sub_condition_val}" data-vtype="${v.type_display}">
                                                            <input class="form-check-input" type="checkbox" value="${v.id}" id="vcb_${index}_${v.id}" onchange="syncVendorIds(${index})">
                                                            <label class="form-check-label small" for="vcb_${index}_${v.id}">
                                                                <div class="fw-bold text-dark">${v.name}</div>
                                                                <div class="vendor-category-label text-muted" style="font-size: 0.65rem; line-height: 1;">
                                                                    ${v.type_display ? v.type_display : ""}
                                                                    ${v.categories && v.categories.length ? " • " + v.categories.join(", ") : ""}
                                                                </div>
                                                            </label>
                                                        </div>
                                                    `).join("")}
                                                </div>
                                            `).join("");
        })()}
                                    </div>
                                    <div id="sel_ven_buds_${index}" class="mt-2 d-flex flex-wrap gap-1"></div>
                                    <input type="hidden" name="vendor_ids_${index}" id="hid_ven_${index}"/>
                                </div>
                            </div>

                            <!-- Right: Data -->
                            <div class="col-lg-7">
                                <div class="row g-2 mb-3">
                                    <div class="col-md-12">
                                        <label class="fw-bold text-primary">ประเภทตาราง</label>
                                        <select name="type_id_${index}" id="type_id_${index}" class="form-select border-primary bg-light" required="required" onchange="onTypeChange(${index})" translate="no">
                                            <!-- Dynamic -->
                                        </select>
                                        <input type="hidden" id="type_id_hidden_${index}" value="${preset ? preset.type_id : ''}"/>
                                    </div>
                                </div>
                                <div class="row g-2 mb-3">
                                    <div class="col-md-8">
                                        <label class="small fw-bold text-muted">วันที่มีผล</label>
                                        <input type="date" name="effective_date_${index}" class="form-control" required onchange="updateRowPrice(${index})" value="${preset ? preset.effective_date : new Date().toISOString().split('T')[0]}"/>
                                    </div>
                                    <div class="col-md-4">
                                        <label class="small fw-bold text-muted">เวลา</label>
                                        <select name="effective_hour_${index}" class="form-select" onchange="updateRowPrice(${index})">
                                            ${Array.from({ length: 24 }, (_, i) => {
            const h = i.toString().padStart(2, '0') + ':00';
            const sel = (preset ? (preset.effective_hour === h) : (i === 8)) ? 'selected' : '';
            return `<option value="${h}" ${sel}>${h}</option>`;
        }).join('')}
                                        </select>
                                        <input type="hidden" name="effective_minute_${index}" value="00"/>
                                    </div>
                                </div>

                                <div class="price-input-group">
                                    <div class="row g-2 text-center small text-muted mb-2">
                                        <div class="col-3" id="lbl_cp25_${index}">ราคาเดิม 25%</div>
                                        <div class="col-3" id="lbl_np25_${index}">ราคาใหม่ 25%</div>
                                        <div class="col-3" id="lbl_cp30_${index}">ราคาเดิม 30%</div>
                                        <div class="col-3" id="lbl_np30_${index}">ราคาใหม่ 30%</div>
                                    </div>
                                    <div class="row g-2">
                                        <div class="col-3" id="wrap_cp25_${index}">
                                            <input type="number" step="0.01" name="current_price_25_${index}" id="cp25_${index}" class="form-control form-control-sm text-center bg-light" readonly value="${preset ? preset.current_price_25 : ''}"/>
                                        </div>
                                        <div class="col-3" id="wrap_np25_${index}">
                                            <input type="number" step="0.01" name="price_25_${index}" class="form-control form-control-sm text-center border-success fw-bold" required value="${preset ? preset.price_25 : ''}"/>
                                        </div>
                                        <div class="col-3" id="wrap_cp30_${index}">
                                            <input type="number" step="0.01" name="current_price_30_${index}" id="cp30_${index}" class="form-control form-control-sm text-center bg-light" readonly value="${preset ? preset.current_price_30 : ''}"/>
                                        </div>
                                        <div class="col-3" id="wrap_np30_${index}">
                                            <input type="number" step="0.01" name="price_30_${index}" class="form-control form-control-sm text-center border-success fw-bold" required value="${preset ? preset.price_30 : ''}"/>
                                        </div>
                                    </div>
                                </div>
                                <div class="mt-2">
                                    <input type="text" name="remark_${index}" class="form-control form-control-sm" placeholder="หมายเหตุรายบรรทัด..." value="${preset ? preset.remark : ''}"/>
                                </div>
                            </div>
                        </div>
                    `;

    div.innerHTML = html;
    container.appendChild(div);

    if (preset) {
        const mgSelect = div.querySelector(`#main_group_ui_${index}`);
        let presetVal = 'rai_normal';
        if (preset.major_group === 'lan') presetVal = 'lan_normal';
        if (preset.table_category === 'special') presetVal = preset.major_group + '_special';
        if (preset.table_category === 'total') presetVal = preset.major_group + '_total';
        mgSelect.value = presetVal;

        onRowHierarchyChange(index, preset.sub_condition, preset.type_id, true);
    } else {
        onRowHierarchyChange(index, null, null, false);
    }

    onRowTargetingChange(index);
    syncVendorIds(); // Ensure new row respects existing selections

    if (preset) {
        if (preset.vendor_ids) {
            setTimeout(() => {
                const vArray = typeof preset.vendor_ids === 'string' ? preset.vendor_ids.split(',') : preset.vendor_ids;
                vArray.forEach(v => {
                    const cb = document.getElementById(`vcb_${index}_${v}`);
                    if (cb) cb.checked = true;
                });
                syncVendorIds(index);
            }, 50);
        }
    }
};

window.filterVendors = function (input, index, type) {
    const filter = input ? input.value.toLowerCase() : '';
    const container = document.getElementById(`sel_${type}_${index}`);
    if (!container) return;

    let targetVType = '';
    if (type === 'ven') {
        const row = document.getElementById('row_' + index);
        if (row) {
            const mg = row.querySelector(`[name="major_group_${index}"]`).value;
            if (mg === 'lan') targetVType = 'ลานมัน';
            if (mg === 'rai') targetVType = 'เกษตรกร';
        }
    }

    const items = container.getElementsByClassName('vendor-item');
    for (let i = 0; i < items.length; i++) {
        let isVisible = true;
        if (type === 'ven' && targetVType) {
            const vtype = items[i].getAttribute('data-vtype');
            if (vtype && vtype !== targetVType) {
                isVisible = false;
            }
        }

        if (isVisible && filter) {
            const txt = (items[i].textContent || items[i].innerText).toLowerCase();
            if (txt.indexOf(filter) === -1) {
                isVisible = false;
            }
        }

        items[i].style.display = isVisible ? "" : "none";
    }

    const wrappers = container.getElementsByClassName('vendor-group-wrapper');
    for (let w of wrappers) {
        const visItems = w.querySelectorAll('.vendor-item:not([style*="display: none"])');
        w.style.display = visItems.length > 0 ? "" : "none";
    }
};

window.syncVendorIds = function (index) {
    const rows = document.querySelectorAll('.entry-row');
    const checkedGlobal = new Map(); // vendorId -> rowIndex

    // 1. First Pass: Collect all checked vendors across all rows
    rows.forEach(row => {
        const idx = row.dataset.index;
        const container = document.getElementById(`sel_ven_${idx}`);
        if (container) {
            const checked = Array.from(container.querySelectorAll('input:checked')).map(cb => cb.value);
            checked.forEach(vId => {
                if (!checkedGlobal.has(vId)) checkedGlobal.set(vId, idx);
            });

            // Sync hidden inputs for THE CURRENT ROW (the one being interacted with) or all rows
            const hiddenInput = document.getElementById(`hid_ven_${idx}`);
            if (hiddenInput) hiddenInput.value = checked.join(',');

            // Update badges for THIS row
            const buds = document.getElementById(`sel_ven_buds_${idx}`);
            if (buds) {
                const finalCheckboxes = Array.from(container.querySelectorAll('input:checked'));
                buds.innerHTML = finalCheckboxes.map(cb => {
                    const nameLabel = cb.closest('.vendor-item').querySelector('.fw-bold').textContent;
                    return `<span class="badge bg-success p-2 d-flex align-items-center gap-1" style="font-size: 0.75rem;">
                                <i class="fa fa-check"></i> ${nameLabel} 
                                <i class="fa fa-times-circle ms-1" style="cursor: pointer; opacity: 0.8;" onclick="uncheckVendor(${idx}, '${cb.value}')"></i>
                            </span>`;
                }).join('');
            }
        }
    });

    // 2. Second Pass: Enable/Disable checkboxes based on whether they are taken elsewhere
    rows.forEach(row => {
        const idx = row.dataset.index;
        const container = document.getElementById(`sel_ven_${idx}`);
        if (container) {
            const checkboxes = container.querySelectorAll('input[type="checkbox"]');
            checkboxes.forEach(cb => {
                const vId = cb.value;
                const isCheckedElsewhere = checkedGlobal.has(vId) && checkedGlobal.get(vId) !== idx;

                if (isCheckedElsewhere) {
                    cb.disabled = true;
                    cb.closest('.vendor-item').style.opacity = '0.5';
                    cb.closest('.vendor-item').title = 'ผู้ขายถูกเลือกในรายการที่ ' + checkedGlobal.get(vId) + ' แล้ว';
                } else {
                    cb.disabled = false;
                    cb.closest('.vendor-item').style.opacity = '1';
                    cb.closest('.vendor-item').title = '';
                }
            });
        }
    });
};

window.uncheckVendor = function (index, vId) {
    const cb = document.getElementById('vcb_' + index + '_' + vId);
    if (cb) { cb.checked = false; syncVendorIds(index); }
};

window.removeRow = function (index) {
    const row = document.getElementById('row_' + index);
    if (document.querySelectorAll('.entry-row').length > 1) {
        row.remove();
        syncVendorIds(); // Re-enable selections that were in this row
    } else {
        showToast('ต้องมีอย่างน้อย 1 รายการ', 'danger');
    }
};

window.showToast = function (message, type = 'info') {
    const container = document.getElementById('toast-container');
    if (!container) return;
    const toast = document.createElement('div');
    toast.className = `custom-toast ${type}`;
    toast.innerHTML = `
        <div class="d-flex align-items-center gap-2">
            <i class="fa fa-${type === 'success' ? 'check-circle' : (type === 'danger' ? 'exclamation-circle' : 'info-circle')}"></i>
            <div>${message}</div>
        </div>
    `;
    container.appendChild(toast);
    setTimeout(() => {
        toast.style.opacity = '0';
        toast.style.transform = 'translateX(20px)';
        toast.style.transition = 'all 0.3s ease';
        setTimeout(() => toast.remove(), 300);
    }, 4000);
};

window.onRowHierarchyChange = function (index, presetSubCondition, presetTypeId, isInitialLoad = false) {
    const row = document.getElementById('row_' + index);
    const mgUI = document.getElementById('main_group_ui_' + index).value;
    const uiCatEl = document.getElementById('ui_category_' + index);

    const typeSel = row.querySelector(`[name="type_id_${index}"]`);
    const targetSel = row.querySelector(`[name="target_type_${index}"]`);
    const hidMG = document.getElementById('hid_mg_' + index);
    const hidTC = document.getElementById('hid_tc_' + index);
    const hidSC = document.getElementById('hid_sc_' + index);

    let mg = mgUI.startsWith('lan') ? 'lan' : 'rai';
    let tcUI = mgUI.endsWith('special') ? 'special' : (mgUI.endsWith('total') ? 'total' : 'normal');

    if (hidMG) hidMG.value = mg;

    let currentUiCat = presetSubCondition || uiCatEl.value;

    if (tcUI === 'normal') {
        uiCatEl.innerHTML = '<option value="none">ปกติ</option>';
        uiCatEl.disabled = true;
    } else {
        uiCatEl.disabled = false;
        const opts = [
            { v: 'qty', t: '\u0e1b\u0e23\u0e34\u0e21\u0e32\u0e13' },
            { v: 'quality', t: '\u0e04\u0e38\u0e13\u0e20\u0e32\u0e1e' },
            { v: 'qty_quality', t: '\u0e1b\u0e23\u0e34\u0e21\u0e32\u0e13 \u0e41\u0e25\u0e30\u0e04\u0e38\u0e13\u0e20\u0e32\u0e1e' },
            { v: 'distance', t: '\u0e17\u0e32\u0e07\u0e44\u0e01\u0e25' },
            { v: 'adhoc', t: '\u0e40\u0e0a\u0e1e\u0e32\u0e30\u0e01\u0e34\u0e08' }
        ];
        let found = opts.find(o => o.v === currentUiCat);
        uiCatEl.innerHTML = opts.map(o => `<option value="${o.v}" ${o.v === (found ? found.v : 'quality') ? 'selected' : ''}>${o.t}</option>`).join('');
    }

    if (targetSel) {
        const optAll = targetSel.querySelector('option[value="all"]');
        const optIndiv = targetSel.querySelector('option[value="individual"]');
        if (tcUI === 'normal') {
            if (optAll) optAll.disabled = false;
            if (optIndiv) optIndiv.disabled = true;
            const prevVal = targetSel.value;
            targetSel.value = 'all';
            if (prevVal !== 'all') onRowTargetingChange(index);
        } else {
            if (optAll) optAll.disabled = true;
            if (optIndiv) optIndiv.disabled = false;
            if (targetSel.value === 'all') {
                targetSel.value = 'individual';
                onRowTargetingChange(index);
            }
        }
    }

    const sc = uiCatEl.value || 'none';
    let tc = tcUI;

    if (hidTC) hidTC.value = tc;
    if (hidSC) hidSC.value = sc;

    // Update UI Labels 
    const lblcp25 = document.getElementById('lbl_cp25_' + index);
    const lblnp25 = document.getElementById('lbl_np25_' + index);
    const lblcp30 = document.getElementById('lbl_cp30_' + index);
    const lblnp30 = document.getElementById('lbl_np30_' + index);

    const wcp25 = document.getElementById('wrap_cp25_' + index);
    const wnp25 = document.getElementById('wrap_np25_' + index);
    const wcp30 = document.getElementById('wrap_cp30_' + index);
    const wnp30 = document.getElementById('wrap_np30_' + index);

    if (tc === 'total') {
        if (lblcp25) { lblcp25.innerText = 'ราคาเดิม'; lblcp25.classList.remove('col-3'); lblcp25.classList.add('col-6'); }
        if (lblnp25) { lblnp25.innerText = 'ราคาใหม่'; lblnp25.classList.remove('col-3'); lblnp25.classList.add('col-6'); }
        if (lblcp30) lblcp30.classList.add('d-none');
        if (lblnp30) lblnp30.classList.add('d-none');

        if (wcp25) { wcp25.classList.remove('col-3'); wcp25.classList.add('col-6'); }
        if (wnp25) { wnp25.classList.remove('col-3'); wnp25.classList.add('col-6'); }
        if (wcp30) wcp30.classList.add('d-none');
        if (wnp30) wnp30.classList.add('d-none');

        const inp_p25 = row.querySelector(`[name="price_25_${index}"]`);
        const inp_p30 = row.querySelector(`[name="price_30_${index}"]`);
        const inp_cp25 = document.getElementById(`cp25_${index}`);
        const inp_cp30 = document.getElementById(`cp30_${index}`);

        if (inp_p25 && inp_p30) {
            if (!inp_p25.oninput_lump_sum) {
                inp_p25.addEventListener('input', function () {
                    const r = document.getElementById('row_' + index);
                    const htc = document.getElementById(`hid_tc_${index}`);
                    if (htc && htc.value === 'total') {
                        const p30 = r.querySelector(`[name="price_30_${index}"]`);
                        if (p30) p30.value = this.value;
                    }
                });
                inp_p25.oninput_lump_sum = true;
            }
            inp_p30.value = inp_p25.value;
        }
        if (inp_cp25 && inp_cp30) inp_cp30.value = inp_cp25.value;
    } else {
        if (lblcp25) { lblcp25.innerText = 'ราคาเดิม 25%'; lblcp25.classList.remove('col-6'); lblcp25.classList.add('col-3'); }
        if (lblnp25) { lblnp25.innerText = 'ราคาใหม่ 25%'; lblnp25.classList.remove('col-6'); lblnp25.classList.add('col-3'); }
        if (lblcp30) { lblcp30.classList.remove('d-none'); lblcp30.classList.add('col-3'); }
        if (lblnp30) { lblnp30.classList.remove('d-none'); lblnp30.classList.add('col-3'); }

        if (wcp25) { wcp25.classList.remove('col-6'); wcp25.classList.add('col-3'); }
        if (wnp25) { wnp25.classList.remove('col-6'); wnp25.classList.add('col-3'); }
        if (wcp30) { wcp30.classList.remove('d-none'); wcp30.classList.add('col-3'); }
        if (wnp30) { wnp30.classList.remove('d-none'); wnp30.classList.add('col-3'); }
    }

    const venList = document.getElementById('sel_ven_' + index);
    if (venList) {
        const selItems = venList.getElementsByClassName('vendor-item');
        const targetSub = (tc === 'normal') ? 'normal' : sc;
        for (let item of selItems) {
            if (item.getAttribute('data-vsub') === targetSub) {
                item.style.backgroundColor = '#e8f5e9';
                item.style.borderLeft = '3px solid #4caf50';
            } else {
                item.style.backgroundColor = 'transparent';
                item.style.borderLeft = 'none';
            }
        }
    }

    filterVendors(document.getElementById('ven_search_' + index), index, 'ven');

    const currentTypeVal = presetTypeId || typeSel.value;
    typeSel.innerHTML = '';

    const filtered = window.typesList.filter(t =>
        t.major_group === mg && t.table_category === tc && t.sub_condition === sc
    );

    if (filtered.length === 0) {
        typeSel.innerHTML = '<option value="">-- ไม่พบประเภทสินค้า --</option>';
    } else {
        filtered.forEach(t => {
            const opt = document.createElement('option');
            opt.value = t.id; opt.textContent = t.name;
            if (t.id.toString() === currentTypeVal?.toString()) opt.selected = true;
            typeSel.appendChild(opt);
        });
        if (!typeSel.value) typeSel.value = filtered[0].id;
    }

    const hidType = document.getElementById(`type_id_hidden_${index}`);
    if (hidType) hidType.value = typeSel.value;
    updateRowPrice(index, isInitialLoad);
};

window.onTypeChange = function (index) {
    const typeSel = document.getElementById(`type_id_${index}`);
    const hidType = document.getElementById(`type_id_hidden_${index}`);
    if (hidType) hidType.value = typeSel.value;
    updateRowPrice(index, false);
};

window.onRowTargetingChange = function (index) {
    const row = document.getElementById('row_' + index);
    const tt = row.querySelector(`[name="target_type_${index}"]`).value;
    const vDiv = document.getElementById('div_vendor_' + index);

    vDiv.classList.add('d-none');
    if (tt === 'individual') vDiv.classList.remove('d-none');
};

window.updateRowPrice = function (index, isInitialLoad = false) {
    const subsidiary = document.getElementById('subsidiary').value;
    const typeId = document.getElementById(`type_id_hidden_${index}`)?.value || document.querySelector(`[name="type_id_${index}"]`).value;
    const dateVal = document.querySelector(`[name="effective_date_${index}"]`).value;
    const hourVal = document.querySelector(`[name="effective_hour_${index}"]`).value;

    const cp25 = document.getElementById(`cp25_${index}`);
    const cp30 = document.getElementById(`cp30_${index}`);
    const p25 = document.querySelector(`[name="price_25_${index}"]`);
    const p30 = document.querySelector(`[name="price_30_${index}"]`);

    const targetTypeInp = document.querySelector(`[name="target_type_${index}"]`);

    if (typeId && dateVal && hourVal) {
        const dtStr = dateVal + " " + hourVal + ":00";

        if (!isInitialLoad) {
            const hVen = document.getElementById(`hid_ven_${index}`);
            if (hVen) hVen.value = '';
            const vBuds = document.getElementById(`sel_ven_buds_${index}`);
            if (vBuds) vBuds.innerHTML = '';
            const vSel = document.getElementById(`sel_ven_${index}`);
            if (vSel) vSel.querySelectorAll('input').forEach(i => i.checked = false);
        }

        fetch('/price_adjustment/get_reference_price', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                jsonrpc: "2.0",
                method: "call",
                params: { subsidiary, type_id: typeId, effective_datetime: dtStr }
            })
        })
            .then(r => r.json())
            .then(d => {
                if (d.result && !d.result.error) {
                    cp25.value = d.result.p25 || 0;
                    cp30.value = d.result.p30 || 0;
                    if (!p25.value) p25.value = d.result.p25 || 0;
                    if (!p30.value) p30.value = d.result.p30 || 0;

                    if (d.result.target_type && targetTypeInp) {
                        // Map group back to individual for UI if needed, but here we just follow response
                        let newTarget = d.result.target_type === 'group' ? 'individual' : d.result.target_type;
                        const opt = targetTypeInp.querySelector(`option[value="${newTarget}"]`);
                        if (opt && opt.disabled) {
                            const validOpt = targetTypeInp.querySelector('option:not([disabled])');
                            if (validOpt) newTarget = validOpt.value;
                        }
                        targetTypeInp.value = newTarget;
                        onRowTargetingChange(index);

                        if (!isInitialLoad) {
                            if (d.result.target_type === 'individual' && d.result.vendor_ids && d.result.vendor_ids.length > 0) {
                                d.result.vendor_ids.forEach(vId => {
                                    const cb = document.getElementById(`vcb_${index}_${vId}`);
                                    if (cb) cb.checked = true;
                                });
                                syncVendorIds(index);
                            }
                        }
                    }
                }
            });
    }
};

window.validateForm = function () {
    let valid = true;
    const typeIds = [];
    const allSelectedVendors = new Map();

    const rows = document.querySelectorAll('.entry-row');
    for (let i = 0; i < rows.length; i++) {
        const row = rows[i];
        const idx = row.dataset.index;
        const tt = row.querySelector(`[name="target_type_${idx}"]`)?.value;
        const tid = row.querySelector(`[name="type_id_${idx}"]`)?.value;
        const tText = row.querySelector(`[name="type_id_${idx}"] option:checked`)?.textContent || 'ไม่ทราบประเภท';

        if (!tid) {
            showToast('กรุณาเลือกประเภทสินค้าในรายการที่ ' + idx, 'warning');
            valid = false; continue;
        }

        if (typeIds.includes(tid)) {
            showToast('พบรายการซ้ำ: เลือกประเภท "' + tText + '" มากกว่า 1 ครั้ง กรุณารวมรายการเข้าด้วยกันครับ', 'danger');
            valid = false;
        } else {
            typeIds.push(tid);
        }

        if (tt === 'individual') {
            const val = document.getElementById('hid_ven_' + idx)?.value || '';
            if (!val) {
                showToast('กรุณาเลือกผู้ขายในรายการที่ ' + idx + ' (ประเภท: ' + tText + ')', 'warning');
                valid = false;
            } else {
                const vids = val.split(',');
                for (let vId of vids) {
                    if (allSelectedVendors.has(vId)) {
                        const otherIdx = allSelectedVendors.get(vId);
                        const vName = document.querySelector(`#vcb_${idx}_${vId}`)?.nextElementSibling?.querySelector('.fw-bold')?.textContent || vId;
                        showToast('พบผู้ขายซ้ำ: "' + vName + '" ถูกเลือกทั้งในรายการที่ ' + otherIdx + ' และ ' + idx + ' กรุณาเลือกเพียงที่เดียวครับ', 'danger');
                        valid = false;
                    }
                    allSelectedVendors.set(vId, idx);
                }
            }
        }
    }

    return valid;
};
// 

