/**
 * ITSM Knowledge Base Bot Widget
 * ปรับปรุงระบบ Event Delegation เพื่อความเสถียรใน Odoo 18 (Portal SPA)
 */
(function() {
    const initBot = () => {
        if (document.getElementById('kb-bot-container')) return;

        // 1. สร้างโครงสร้าง UI ของ Bot Widget
        const botContainer = document.createElement('div');
        botContainer.id = 'kb-bot-container';
        botContainer.className = 'kb-bot-closed';
        botContainer.innerHTML = `
            <div id="kb-bot-trigger" class="shadow-lg" title="ผู้ช่วยอัจฉริยะ ITSM">
                <div class="bot-icon">🤖</div>
                <div class="bot-notification-dot"></div>
            </div>
            <div id="kb-bot-window" class="shadow-lg border">
                <div class="bot-header">
                    <div class="d-flex align-items-center">
                        <div class="bot-mini-avatar me-2">🤖</div>
                        <div>
                            <div class="fw-bold text-white">ผู้ช่วยไอที (Bot)</div>
                            <div class="small text-white-50"><span class="online-indicator"></span> ออนไลน์</div>
                        </div>
                    </div>
                    <button id="bot-close" class="btn-close btn-close-white" aria-label="Close"></button>
                </div>
                <div class="bot-body bg-light">
                    <div id="bot-welcome" class="p-3">
                        <div class="alert alert-info border-0 shadow-sm" style="background-color: #f0f9ff; color: #0369a1; border-radius: 15px;">
                            <p class="mb-2"><strong>สวัสดีครับ!</strong> มีอะไรให้ผมช่วยดูแลไหมครับ? ลองพิมพ์ปัญหาที่พบ หรือเลือกหัวข้อยอดนิยมได้เลยครับ</p>
                        </div>
                        <div class="quick-suggests d-flex flex-wrap gap-2 mb-3 mt-3">
                            <button class="btn btn-sm btn-outline-primary bot-quick-btn shadow-sm" data-query="wifi">ต่อ Wifi ไม่ได้</button>
                            <button class="btn btn-sm btn-outline-primary bot-quick-btn shadow-sm" data-query="printer">เครื่องพิมพ์เสีย</button>
                            <button class="btn btn-sm btn-outline-primary bot-quick-btn shadow-sm" data-query="password">ลืมรหัสผ่าน</button>
                            <button class="btn btn-sm btn-outline-primary bot-quick-btn shadow-sm" data-query="vpn">เข้า VPN</button>
                        </div>
                    </div>
                    <div class="p-3 border-top bg-white">
                        <div class="input-group">
                            <input type="text" id="bot-input" class="form-control border-0 shadow-none bg-light" placeholder="พิมพ์ถามตรงนี้..." autocomplete="off">
                            <button id="bot-send" class="btn btn-primary px-3 rounded-pill ms-2 shadow-sm"><i class="fa fa-search"></i></button>
                        </div>
                    </div>
                    <div id="bot-results" class="p-3 overflow-auto" style="max-height: 300px; min-height: 100px;"></div>
                </div>
                <div class="bot-footer small text-center text-muted p-2 border-top bg-white">
                    ระบบค้นหาอัตโนมัติ ITSM
                </div>
            </div>
        `;
        document.body.appendChild(botContainer);
    };

    // เปิด/ปิดหน้าต่างบอท
    const toggleBot = () => {
        const botContainer = document.getElementById('kb-bot-container');
        if (!botContainer) return;
        
        const isOpen = botContainer.classList.contains('kb-bot-open');
        if (isOpen) {
            botContainer.classList.remove('kb-bot-open');
            botContainer.classList.add('kb-bot-closed');
        } else {
            botContainer.classList.add('kb-bot-open');
            botContainer.classList.remove('kb-bot-closed');
            const input = document.getElementById('bot-input');
            if (input) input.focus();
            
            const dot = document.querySelector('.bot-notification-dot');
            if (dot) dot.style.display = 'none';
        }
    };

    let chatHistory = []; // เก็บประวัติการคุย

    // ค้นหา (Search Logic) แบบ Chat
    const performSearch = (query) => {
        const resultsDiv = document.getElementById('bot-results');
        const welcomeDiv = document.getElementById('bot-welcome');
        const inputField = document.getElementById('bot-input');
        if (!resultsDiv) return;

        if (!query || query.length < 2) return;
        
        if (welcomeDiv) welcomeDiv.style.display = 'none';

        // 1. นำคำถามของผู้ใช้มาแสดงใน Chat UI ทันที
        const userBubble = document.createElement('div');
        userBubble.className = 'text-end mb-3';
        userBubble.innerHTML = `<span class="bg-primary text-white p-2 rounded-3 d-inline-block small shadow-sm text-start" style="max-width: 85%;">${query}</span>`;
        resultsDiv.appendChild(userBubble);
        
        // เลื่อนลงล่างสุด
        resultsDiv.scrollTop = resultsDiv.scrollHeight;
        if (inputField) inputField.value = '';

        // 2. แสดงสถานะกำลังพิมพ์ (Typing indicator)
        const typingIndicator = document.createElement('div');
        typingIndicator.id = 'typing-indicator';
        typingIndicator.className = 'text-muted small mb-3';
        typingIndicator.innerHTML = '<i class="fa fa-spinner fa-spin me-2"></i>กำลังหาคำตอบ...';
        resultsDiv.appendChild(typingIndicator);
        resultsDiv.scrollTop = resultsDiv.scrollHeight;
        
        // 3. ยิง API พร้อมส่ง history ไปด้วย
        fetch("/it/knowledge/search", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ 
                jsonrpc: "2.0", 
                method: "call", 
                params: { 
                    query: query,
                    history: chatHistory
                } 
            })
        })
        .then(response => response.json())
        .then(data => {
            if (document.getElementById('typing-indicator')) document.getElementById('typing-indicator').remove();

            const results = (data.result && data.result.results) || [];
            const smart_answer = (data.result && data.result.smart_answer) || false;
            
            let html = '';
            let botTextResponse = "";

            if (smart_answer) {
                botTextResponse = smart_answer;
                html += `
                    <div class="ai-chat-bubble mb-3">
                        <div class="d-flex align-items-center mb-1">
                            <div class="mini-bot-icon me-2 shadow-sm" style="background: #0369a1; color: white; width: 20px; height: 20px; border-radius: 50%; display: flex; align-items: center; justify-content: center; font-size: 10px;">🤖</div>
                            <span class="fw-bold text-primary" style="font-size: 0.75rem;">IT Assistant</span>
                        </div>
                        <div class="p-2 rounded-3 shadow-sm bg-white" style="border: 1px solid #e0f2fe; color: #1e293b; border-bottom-left-radius: 2px !important; display: inline-block; max-width: 90%;">
                            <div class="small lh-base">${smart_answer.replace(/\n/g, '<br>')}</div>
                        </div>
                    </div>
                `;
            }

            if (results.length > 0) {
                html += '<div class="kb-section mb-3 ms-4 px-2 py-1 border-start border-primary border-2 bg-light rounded">';
                html += '<div class="fw-bold text-muted" style="font-size: 0.7rem;"><i class="fa fa-link me-1"></i>อ้างอิงบทความ:</div>';
                results.forEach(res => {
                    html += `
                        <div class="mt-1">
                            <a href="${res.url}" target="_blank" class="fw-bold text-primary text-decoration-none hover-blue" style="font-size: 0.75rem;">- ${res.title}</a>
                        </div>
                    `;
                });
                html += '</div>';
                if (!botTextResponse) botTextResponse = "พบเอกสารอ้างอิงที่เกี่ยวข้องกับที่คุณค้นหาดังนี้ครับ";
            } 
            
            if (!smart_answer && results.length === 0) {
                html = '<div class="mb-3 text-start"><span class="bg-light text-muted p-2 rounded-3 d-inline-block small" style="border-bottom-left-radius: 2px !important;">ขออภัยครับ ไม่พบข้อมูลที่ต้องการ หรืออาจเกิดจากระบบ AI ยังไม่ได้ตั้งค่า API Key ครับ</span></div>';
                botTextResponse = "ขออภัย ไม่พบข้อมูลครับ";
            }

            // นำ HTML ใส่ต่อท้าย
            const botBubble = document.createElement('div');
            botBubble.innerHTML = html;
            resultsDiv.appendChild(botBubble);
            resultsDiv.scrollTop = resultsDiv.scrollHeight;

            // 4. บันทึก History สำหรับสนทนาครั้งถัดไป
            chatHistory.push({ role: "user", text: query });
            chatHistory.push({ role: "model", text: botTextResponse });

            // กัน History ยาวเกินไปให้จำแค่ 6 ข้อความล่าสุด (3 turn)
            if (chatHistory.length > 6) chatHistory = chatHistory.slice(-6);
        })
        .catch(err => {
            console.error("Bot Search Error:", err);
            if (document.getElementById('typing-indicator')) document.getElementById('typing-indicator').remove();
            
            const errBubble = document.createElement('div');
            errBubble.innerHTML = '<div class="mb-3 text-start"><span class="bg-danger text-white p-2 rounded-3 d-inline-block small">เกิดข้อผิดพลาดในการเชื่อมต่อ กรุณาลองใหม่</span></div>';
            resultsDiv.appendChild(errBubble);
            resultsDiv.scrollTop = resultsDiv.scrollHeight;
        });
    };

    // Event Delegation for Clicks
    document.addEventListener('click', (e) => {
        // Toggle from floating button
        if (e.target.closest('#kb-bot-trigger')) {
            toggleBot();
            return;
        }
        
        // Toggle from dashboard card
        if (e.target.closest('#kb-bot-dashboard-trigger')) {
            e.preventDefault();
            const botContainer = document.getElementById('kb-bot-container');
            if (botContainer && !botContainer.classList.contains('kb-bot-open')) {
                toggleBot();
            }
            return;
        }
        
        // Close button
        if (e.target.closest('#bot-close')) {
            toggleBot();
            return;
        }
        
        // Send button
        if (e.target.closest('#bot-send')) {
            const input = document.getElementById('bot-input');
            if (input) performSearch(input.value);
            return;
        }

        // Quick suggest buttons
        const quickBtn = e.target.closest('.bot-quick-btn');
        if (quickBtn) {
            const q = quickBtn.getAttribute('data-query');
            const input = document.getElementById('bot-input');
            if (input) {
                input.value = quickBtn.innerText;
                performSearch(q);
            }
            return;
        }
    });

    // Handle Enter key
    document.addEventListener('keypress', (e) => {
        if (e.key === 'Enter' && e.target.id === 'bot-input') {
            performSearch(e.target.value);
        }
    });

    // Init on load and after SPA navigation
    window.addEventListener('load', initBot);
    // สำหรับ Odoo 18 ที่อาจใช้การโหลดหน้าแบบใหม่
    document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'visible') initBot();
    });
    
    // ตั้งเวลาเช็คเป็นระยะๆ เผื่อลืมโหลด
    setInterval(initBot, 2000);

    // Initial run
    if (document.readyState === 'complete' || document.readyState === 'interactive') {
        initBot();
    }
})();
