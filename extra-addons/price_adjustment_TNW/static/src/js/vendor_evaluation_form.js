/* ===================================================================
   Vendor Evaluation Form JavaScript
   ระบบประเมินผู้ขายวัตถุดิบ - โลจิกการคำนวณคะแนนสด
   =================================================================== */
(function () {
    'use strict';

    function initEvaluationForm() {
        var searchInput = document.getElementById('vendorSearchInput');
        var select = document.getElementById('vendorSelect');
        var companySelect = document.getElementById('companySelect');
        var metricInputs = document.querySelectorAll('.metric-input');
        var manualInputs = document.querySelectorAll('.manual-metric-input');
        var targetQtySpan = document.getElementById('targetQuantityDisplay');
        var targetStarchSpan = document.getElementById('targetStarchDisplay');
        var impPercentSpan = document.getElementById('impurityPercentDisplay');
        var liveTotalSpan = document.getElementById('liveTotalScore');
        var liveGradeSpan = document.getElementById('liveGrade');

        if (!select) return;

        var vendorTargets = {};
        try {
            var raw = document.getElementById('vendorTargetsData');
            if (raw) vendorTargets = JSON.parse(raw.value || '{}');
        } catch (e) {
            console.error('Error parsing vendor targets:', e);
        }

        var criteria = [];
        try {
            var rawCriteria = document.getElementById('criteriaData');
            if (rawCriteria) criteria = JSON.parse(rawCriteria.value || '[]');
        } catch (e) {
            console.error('Error parsing criteria:', e);
        }

        var scoreLabels = {};
        document.querySelectorAll('.criteria-row').forEach(function (row) {
            var name = row.getAttribute('data-criteria-name');
            scoreLabels[name] = row.querySelector('.score-display');
        });

        function updateLiveScore() {
            var vendorId = select.value;
            var companyId = companySelect ? companySelect.value : 'default';

            var v_data = vendorTargets[vendorId] || { 'default': { target_quantity: 0, target_starch: 30 } };
            var target = v_data[companyId] || v_data['default'];

            // อัปเดตแสดงเป้าหมาย
            if (targetQtySpan) targetQtySpan.textContent = (target.target_quantity || 0).toLocaleString();
            if (targetStarchSpan) targetStarchSpan.textContent = (target.target_starch || 30);

            var actualQtyEl = document.getElementById('actualQuantity');
            var actualStarchEl = document.getElementById('actualStarch');
            var impWeightEl = document.getElementById('impurityWeight');

            var actualQty = parseFloat(actualQtyEl ? actualQtyEl.value : 0) || 0;
            var actualStarch = parseFloat(actualStarchEl ? actualStarchEl.value : 0) || 0;
            var impWeight = parseFloat(impWeightEl ? impWeightEl.value : 0) || 0;

            var totalWeighted = 0;
            var totalWeightUsed = 0;

            criteria.forEach(function (c) {
                var score = 0;

                if (actualQty <= 0 && c.method !== 'manual') {
                    score = 0;
                } else if (c.method === 'quantity') {
                    if (target.target_quantity > 0) {
                        score = Math.min(c.max_score, Math.round((actualQty / target.target_quantity) * c.max_score));
                    }
                } else if (c.method === 'quality') {
                    if (actualStarch >= 30) score = c.max_score;
                    else if (actualStarch < 15) score = 1;
                    else score = Math.round(1 + ((actualStarch - 15) / 15) * (c.max_score - 1));
                } else if (c.method === 'impurity') {
                    var impPercent = (impWeight / actualQty) * 100 || 0;
                    if (impPercentSpan) impPercentSpan.textContent = impPercent.toFixed(2);

                    if (impPercent <= 1.0) score = c.max_score;
                    else if (impPercent <= 2.0) score = Math.max(1, c.max_score - 1);
                    else if (impPercent <= 3.0) score = Math.max(1, c.max_score - 2);
                    else if (impPercent <= 4.0) score = Math.max(1, c.max_score - 3);
                    else score = 1;
                } else if (c.method === 'manual') {
                    var manualInput = document.getElementById('manualScore_' + c.id);
                    var manualValDisplay = document.getElementById('manualValue_' + c.id);
                    if (manualInput) {
                        score = parseInt(manualInput.value) || 0;
                        if (manualValDisplay) manualValDisplay.textContent = score;
                    }
                }

                // Update internal score display if it exists in the hidden table
                if (scoreLabels[c.name]) scoreLabels[c.name].textContent = score;

                // Add to weighted total (Target is 100)
                if (c.max_score > 0) {
                    totalWeighted += (score / c.max_score) * c.weight;
                    totalWeightUsed += c.weight;
                }
            });

            var finalScore = Math.round(totalWeighted);
            if (liveTotalSpan) liveTotalSpan.textContent = finalScore;

            // เกรดแบบละเอียด A+ ถึง F
            var grade = 'เกรด F';
            var badgeClass = 'bg-white text-danger';
            if (finalScore >= 95) { grade = 'เกรด A+'; badgeClass = 'bg-white text-success'; }
            else if (finalScore >= 85) { grade = 'เกรด A-'; badgeClass = 'bg-white text-success'; }
            else if (finalScore >= 80) { grade = 'เกรด B+'; badgeClass = 'bg-white text-primary'; }
            else if (finalScore >= 70) { grade = 'เกรด B-'; badgeClass = 'bg-white text-primary'; }
            else if (finalScore >= 65) { grade = 'เกรด C+'; badgeClass = 'bg-white text-warning'; }
            else if (finalScore >= 60) { grade = 'เกรด C-'; badgeClass = 'bg-white text-warning'; }
            else if (finalScore >= 55) { grade = 'เกรด D+'; badgeClass = 'bg-white text-danger'; }
            else if (finalScore >= 50) { grade = 'เกรด D-'; badgeClass = 'bg-white text-danger'; }

            if (liveGradeSpan) {
                liveGradeSpan.textContent = grade;
                liveGradeSpan.className = 'badge px-3 py-2 fw-bold ' + badgeClass;
            }
        }

        // ฟังก์ชันค้นหาผู้ขาย
        if (searchInput) {
            var options = Array.from(select.querySelectorAll('option[data-search]'));
            var optgroups = Array.from(select.querySelectorAll('optgroup'));
            searchInput.addEventListener('input', function () {
                var searchTerm = this.value.toLowerCase().trim();
                options.forEach(function (option) {
                    option.style.display = option.getAttribute('data-search').indexOf(searchTerm) >= 0 ? '' : 'none';
                });
                optgroups.forEach(function (group) {
                    var hasVisible = Array.from(group.querySelectorAll('option')).some(function (o) { return o.style.display !== 'none'; });
                    group.style.display = hasVisible ? '' : 'none';
                });
            });
        }

        // ผูก event listeners สำหรับการอัปเดต live
        metricInputs.forEach(function (input) { input.addEventListener('input', updateLiveScore); });
        manualInputs.forEach(function (input) { input.addEventListener('input', updateLiveScore); });
        select.addEventListener('change', updateLiveScore);
        if (companySelect) companySelect.addEventListener('change', updateLiveScore);

        // เรียกครั้งแรกทันทีเมื่อโหลดหน้า
        updateLiveScore();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initEvaluationForm);
    } else {
        initEvaluationForm();
    }
})();
