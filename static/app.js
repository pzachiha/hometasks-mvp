(() => {
'use strict';
const API = '/api/v1', tg = window.Telegram?.WebApp;
let token = null, groupId = null, members = [], tasks = [], timer = null, toastTimer, selectedDay = 0;

const today = () => { const d = new Date(); d.setHours(0,0,0,0); return d };
const isoDate = d => `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
const parseDate = s => { if(!s) return today(); const [y,m,d] = String(s).slice(0,10).split('-').map(Number); return new Date(y,m-1,d) };

const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

function toast(s) {
    $('toast').textContent = s;
    $('toast').classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => $('toast').classList.remove('show'), 2600);
}

function memberName(id) {
    const m = members.find(x => Number(x.telegram_id) === Number(id));
    return m ? (m.username || `Пользователь ${m.telegram_id}`) : 'Не назначено';
}

async function api(method, path, body) {
    const h = {};
    if (token) h.Authorization = 'Bearer ' + token;
    if (body !== undefined) h['Content-Type'] = 'application/json';
    
    try {
        const r = await fetch(API + path, {method, headers:h, body: body===undefined ? undefined : JSON.stringify(body)});
        let d = {};
        try { d = await r.json(); } catch {}
        if (!r.ok) throw Error(d.detail || `Ошибка ${r.status}`);
        return d;
    } catch (e) {
        console.error("API Error:", e);
        throw e;
    }
}

async function login() {
    if (!tg?.initData) {
        $('login-hint').textContent = 'Вход доступен только при открытии приложения внутри Telegram.';
        return toast('Откройте HomeTasks внутри Telegram');
    }
    try {
        const f = new URLSearchParams();
        f.set('init_data', tg.initData);
        const r = await fetch(API+'/auth/login', {method:'POST', body:f});
        const d = await r.json();
        if (!r.ok) throw Error(d.detail || 'Ошибка входа');
        token = d.access_token;
        $('login-screen').classList.add('hidden');
        $('main-screen').classList.remove('hidden');
        tg.expand?.();
        await loadGroups();
        toast('Рады видеть вас!');
    } catch(e) { toast(e.message); }
}

async function loadGroups() {
    try {
        const a = await api('GET','/groups/'), s = $('group-selector'), old = groupId;
        s.innerHTML = '<option value="">Выберите группу</option>' + a.map(g => `<option value="${g.id}">${esc(g.name)}</option>`).join('');
        if (a.length) {
            const id = a.some(g => g.id===old) ? old : a[0].id;
            s.value = id;
            await selectGroup(id);
        } else {
            groupId = null;
            $('workspace').classList.add('hidden');
        }
    } catch(e) { toast("Не удалось загрузить группы: " + e.message); }
}

async function createGroup(e) {
    e.preventDefault();
    const name = $('new-group-name').value.trim();
    if (!name) return;
    try {
        const g = await api('POST','/groups/',{name});
        $('new-group-name').value = '';
        await loadGroups(); // Перезагружаем список и выбираем новую группу
        $('group-selector').value = g.id;
        $('invite-code').textContent = 'Код приглашения: ' + g.invite_code;
        $('invite-code').classList.remove('hidden');
        toast('Группа создана');
    } catch(x) { toast(x.message); }
}

async function deleteGroup() {
    if (!groupId || !confirm('Удалить группу? Это действие нельзя отменить.')) return;
    try {
        await api('DELETE', `/groups/${groupId}`);
        groupId = null;
        await loadGroups();
        toast('Группа удалена');
    } catch(e) { toast(e.message); }
}

async function selectGroup(id) {
    clearInterval(timer);
    groupId = id ? Number(id) : null;
    if (!groupId) { $('workspace').classList.add('hidden'); return; }
    $('workspace').classList.remove('hidden');
    $('invite-code').classList.add('hidden');
    await refresh(false);
    timer = setInterval(() => refresh(false), 30000);
}

async function refresh(show=true) {
    if (!groupId) return;
    try {
        // Запрашиваем данные параллельно
        const [m, t] = await Promise.all([
            api('GET',`/groups/${groupId}/members`), 
            api('GET',`/tasks/group/${groupId}`)
        ]);
        members = m; 
        tasks = t;
        
        // Принудительная перерисовка всех блоков
        renderMembers(); 
        renderTasks(); 
        renderCalendar();
        
        if (show) toast('Данные обновлены');
    } catch(e) { 
        if(show) toast(e.message); 
        else console.error("Background refresh error:", e); 
    }
}

function renderMembers() {
    $('member-count').textContent = members.length;
    $('people-count').textContent = members.length;
    
    if (members.length === 0) {
        $('members-list').innerHTML = '<div class="empty">Добавьте первого участника — вместе будет проще.</div>';
    } else {
        $('members-list').innerHTML = members.map(m => {
            const n = m.username || `Пользователь ${m.telegram_id}`;
            return `<div class="member">
                <span><i class="avatar">${esc(n[0]?.toUpperCase()||'У')}</i>${esc(n)}</span>
                <button class="mini del" data-remove="${m.id}" title="Удалить">×</button>
            </div>`;
        }).join('');
    }

    // Обновляем селект исполнителей, сохраняя текущий выбор если возможно
    const s = $('task-assignee'), v = s.value;
    s.innerHTML = '<option value="">Не назначать пока</option>' + members.map(m => 
        `<option value="${m.telegram_id}">${esc(m.username||m.telegram_id)}</option>`
    ).join('');
    
    // Восстанавливаем выбор, если участник всё ещё в списке
    if (v && [...s.options].some(o => o.value === v)) {
        s.value = v;
    } else {
        s.value = "";
    }
}

async function addMember(e) {
    e.preventDefault();
    const user_name = $('new-member-name').value.trim();
    if (!user_name) return;
    try {
        await api('POST','/groups/members/',{group_id:groupId,user_name});
        $('new-member-name').value = '';
        await refresh(false); // Полное обновление после добавления
        toast('Участник добавлен');
    } catch(x) { toast(x.message); }
}

async function removeMember(id) {
    if (!confirm('Удалить участника из группы?')) return;
    try {
        await api('DELETE',`/groups/${groupId}/members/${id}`);
        await refresh(false);
        toast('Участник удалён');
    } catch(e) { toast(e.message); }
}

function plural(n) {
    return n%10===1 && n%100!==11 ? 'задача' : n%10>=2 && n%10<=4 && !(n%100>=12 && n%100<=14) ? 'задачи' : 'задач';
}

function dueOn(t, date) {
    if (!t.due_date) return false;
    const base = parseDate(t.due_date), diff = Math.round((date-base)/86400000);
    const unit = t.recurrence_unit || 'week', interval = Number(t.recurrence_interval || 1);
    if (diff < 0) return false;
    if (unit === 'day') return diff % interval === 0;
    if (unit === 'week') {
        const w = Array.isArray(t.weekdays) && t.weekdays.length ? t.weekdays : [base.getDay()];
        const weeks = Math.floor(diff / 7);
        return w.includes(date.getDay()) && Math.floor(diff/7) % interval === 0 && date >= base;
    }
    const months = (date.getFullYear()-base.getFullYear())*12 + date.getMonth()-base.getMonth();
    const lastDay = new Date(date.getFullYear(), date.getMonth()+1, 0).getDate();
    return months >= 0 && months % interval === 0 && date.getDate() === Math.min(base.getDate(), lastDay);
}

function isDone(t) { return !!t.completed_at && !!t.due_date && parseDate(t.due_date) > today(); }

function renderTasks() {
    const active = tasks.filter(t => t.is_active !== false);
    const done = active.filter(isDone);
    $('total-count').textContent = active.length;
    $('done-count').textContent = done.length;
    $('task-caption').textContent = active.length ? `${active.length} ${plural(active.length)}` : 'Пока нет задач';

    if (active.length === 0) {
        $('tasks-list').innerHTML = '<div class="empty">Здесь пока тихо и спокойно ✨<br>Добавьте первую задачу выше.</div>';
        return;
    }

    $('tasks-list').innerHTML = active.map(t => {
        const d = isDone(t);
        const unit = t.recurrence_unit || 'week';
        const freq = unit==='day'?'дн.':unit==='month'?'мес.':'нед.';
        const days = (t.weekdays||[]).length && unit==='week' ? ' · '+t.weekdays.map(x=>['Вс','Пн','Вт','Ср','Чт','Пт','Сб'][x]).join(', ') : '';
        const date = t.due_date ? parseDate(t.due_date).toLocaleDateString('ru-RU',{day:'numeric',month:'short'}) : 'срок не задан';
        
        return `<article class="task ${d?'done':''}">
            <button class="check" data-act="complete" data-id="${t.id}" title="Выполнить">${d?'✓':'○'}</button>
            <div class="task-info">
                <div class="task-name">${esc(t.title)}</div>
                <div class="meta">${esc(memberName(t.assigned_to_telegram_id))} · до ${date} · раз в ${t.recurrence_interval||1} ${freq}${days}${t.auto_rotate?' · ↻ очередь':''}${d?' · выполнено':''}</div>
            </div>
            <div class="actions">
                <button class="mini" data-act="skip" data-id="${t.id}" title="Сбросить исполнителя">↷</button>
                <button class="mini del" data-act="delete" data-id="${t.id}" title="Удалить">×</button>
            </div>
        </article>`;
    }).join('');
}

function renderCalendar() {
    const start = today();
    const week = ['Вс','Пн','Вт','Ср','Чт','Пт','Сб'];
    const dates = Array.from({length:7}, (_,i) => new Date(start.getFullYear(), start.getMonth(), start.getDate()+i));

    $('week-label').textContent = dates[0].toLocaleDateString('ru-RU',{day:'numeric',month:'long'}) + ' — ' + dates[6].toLocaleDateString('ru-RU',{day:'numeric',month:'long'});

    $('calendar').innerHTML = dates.map((d,i) => {
        const count = tasks.filter(t => t.is_active!==false && dueOn(t,d)).length;
        return `<button class="cal-day ${i===selectedDay?'selected':''} ${i===0?'today':''}" data-day="${i}">
            <span class="dow">${week[d.getDay()]}</span>
            <span class="num">${d.getDate()}</span>
            <span class="dots">${Array.from({length:Math.min(count,4)}, () => '<i></i>').join('')}</span>
        </button>`;
    }).join('');

    // Безопасная отрисовка деталей дня
    let detail = document.getElementById('day-detail');
    if (!detail) {
        detail = document.createElement('div');
        detail.id = 'day-detail';
        detail.className = 'day-detail';
        const cal = document.getElementById('calendar');
        if(cal) cal.after(detail);
    }
    
    if (detail) {
        const date = dates[selectedDay];
        const items = tasks.filter(t => t.is_active!==false && dueOn(t,date));
        detail.innerHTML = `<b>${selectedDay===0?'Сегодня':date.toLocaleDateString('ru-RU',{weekday:'long',day:'numeric',month:'long'})}</b><br>${items.length ? items.map(t => `• ${esc(t.title)} — ${esc(memberName(t.assigned_to_telegram_id))}`).join('<br>') : 'На этот день задач нет. Можно немного отдохнуть ☕'}`;
    }
}

async function createTask(e) {
    e.preventDefault();
    const title = $('new-task-title').value.trim();
    const a = $('task-assignee').value;
    const unit = $('task-unit').value;
    const interval = Number($('task-interval').value);
    const days = [...document.querySelectorAll('.weekdays input:checked')].map(x => Number(x.value));
    if (!title) return toast('Напишите название задачи');
    if (unit==='week' && !days.length) return toast('Выберите хотя бы один день недели');

    const due = $('task-due').value || isoDate(today());
    const b = {
        title,
        assigned_to_telegram_id: a ? Number(a) : null,
        due_date: due,
        recurrence_unit: unit,
        recurrence_interval: interval,
        weekdays: unit==='week' ? days : [],
        auto_rotate: $('task-auto-rotate').checked
    };

    try {
        await api('POST',`/tasks/group/${groupId}`, b);
        $('new-task-title').value = '';
        $('task-assignee').value = '';
        $('task-auto-rotate').checked = false;
        await refresh(false);
        toast('Задача добавлена в расписание');
    } catch(x) { toast(x.message); }
}

async function taskAction(act, id) {
    try {
        if (act === 'complete') {
            const t = tasks.find(x => x.id === Number(id));
            if (isDone(t)) return toast('Задача уже выполнена до следующего срока');
            await api('PUT',`/tasks/${id}`,{completed_at:new Date().toISOString()});
            toast('Выполнено! Срок перенесён, очередь обновлена если включено');
        } else if (act === 'skip') {
            await api('PUT',`/tasks/${id}/skip`);
            toast('Исполнитель сброшен');
        } else {
            if (!confirm('Удалить задачу?')) return;
            await api('DELETE',`/tasks/${id}`);
            toast('Задача удалена');
        }
        await refresh(false);
    } catch(e) { toast(e.message); }
}

async function rotate() {
    if (!groupId) return;
    if (members.length < 1) return toast('Сначала добавьте участников');
    if (!confirm('Распределить все активные задачи по очереди между участниками?')) return;
    try {
        const d = await api('POST',`/tasks/group/${groupId}/rotate`);
        await refresh(false);
        toast(d.message || 'Задачи распределены по очереди');
    } catch(e) { toast(e.message); }
}

// Event listeners
$('login-button').addEventListener('click', login);
$('create-group-form').addEventListener('submit', createGroup);
$('delete-group-button').addEventListener('click', deleteGroup);
$('group-selector').addEventListener('change', e => selectGroup(e.target.value).catch(x => toast(x.message)));
$('add-member-form').addEventListener('submit', addMember);
$('create-task-form').addEventListener('submit', createTask);
$('refresh-button').addEventListener('click', () => refresh(true));
$('rotate-button').addEventListener('click', rotate);
$('tasks-list').addEventListener('click', e => { const b = e.target.closest('[data-act]'); if(b) taskAction(b.dataset.act, b.dataset.id); });
$('members-list').addEventListener('click', e => { const b = e.target.closest('[data-remove]'); if(b) removeMember(b.dataset.remove); });
$('calendar').addEventListener('click', e => { const b = e.target.closest('[data-day]'); if(b) { selectedDay = Number(b.dataset.day); renderCalendar(); } });
$('task-unit').addEventListener('change', e => $('weekday-wrap').classList.toggle('hidden', e.target.value !== 'week'));
$('task-due').value = isoDate(today());

if (tg) { tg.ready(); tg.expand?.(); tg.setHeaderColor?.('#f7f6f0'); tg.setBackgroundColor?.('#f7f6f0'); }
})();