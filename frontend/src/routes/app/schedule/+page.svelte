<script lang="ts">
  import { onMount } from 'svelte';
  import { page } from '$app/stores';
  import { currentUser } from '$lib/stores/auth';
  import {
    getWeeklySchedule, listLessons, createLesson, createRecurringLessons, createGroupLessons, createRecurringGroupLessons, updateLesson, updateLessonSeries, cancelLesson, completeLesson, deleteLesson, listGroupMembers, addStudentToGroup, addStudentToSeries, restoreLessonRescheduled, rescheduleLesson,
    LESSON_TYPE_LABELS, LESSON_STATUS_LABELS, LESSON_STATUS_COLORS,
    WEEKDAY_SHORT,
    type LessonList, type LessonType, type RecurrenceApplyTo, type WeeklySchedule, type LessonGroupMember, type WeekdayTime,
  } from '$lib/api/schedule';
  import { listStudents, type StudentList } from '$lib/api/students';
  import { listUsers, type UserRead } from '$lib/api/users';
  import { listContracts } from '$lib/api/contracts';
  import {
    addDays,
    startOfGridWeek,
    toISODate,
    toLocalISO,
    localTimeToUTC,
    localDateKey,
    formatTimeSP,
    todayWeekdayIndexSP,
  } from '$lib/util/datetime';
  import MonthCalendarGrid from '$lib/components/schedule/MonthCalendarGrid.svelte';
  import ScopeSelector from '$lib/components/schedule/ScopeSelector.svelte';
  import DayTimeline from '$lib/components/schedule/DayTimeline.svelte';
  import { deleteBlock, type TimeBlockRead } from '$lib/api/schedule';
  import MonthNavigator from '$lib/components/schedule/MonthNavigator.svelte';
  import CapacityPanel from '$lib/components/schedule/CapacityPanel.svelte';
  import { sendLessonReminderSelf } from '$lib/api/notifications';

  // ---------------------------------------------------------------------------
  // Estado da semana
  // ---------------------------------------------------------------------------

  // Calcula a segunda-feira da semana atual
  function getMonday(d: Date): Date {
    const day = new Date(d);
    const dow = day.getDay(); // 0=dom
    const diff = dow === 0 ? -6 : 1 - dow;
    day.setDate(day.getDate() + diff);
    day.setHours(0, 0, 0, 0);
    return day;
  }

  function toISO(d: Date): string {
    const y = d.getFullYear();
    const m = String(d.getMonth() + 1).padStart(2, '0');
    const day = String(d.getDate()).padStart(2, '0');
    return `${y}-${m}-${day}`;
  }

  // toLocalISO / localTimeToUTC / localDateKey importados de $lib/util/datetime
  // (antes existiam cópias locais que usavam o fuso do navegador — bug do
  // dia errado em recorrências noturnas e em browsers fora de SP).

  // ---------------------------------------------------------------------------
  // Modo de visualização — Mês (padrão) / Semana / Dia.
  // Persistido em localStorage pra preservar última escolha do usuário; default
  // = 'month' no primeiro acesso (alinhado com pedido do usuário).
  // ---------------------------------------------------------------------------
  type View = 'month' | 'week' | 'day';
  const VIEW_KEY = 'bazarof_schedule_view';
  let view: View = 'month';
  function setView(v: View) {
    view = v;
    if (typeof localStorage !== 'undefined') localStorage.setItem(VIEW_KEY, v);
  }
  // Tuplas tipadas para o segmented control. Sem isso, Svelte infere `string`
  // no destructuring do {#each} e setView(v) reclama de typing.
  const VIEW_OPTIONS: Array<{ v: View; label: string }> = [
    { v: 'month', label: 'Mês' },
    { v: 'week',  label: 'Semana' },
    { v: 'day',   label: 'Dia' },
  ];

  let weekMonday: Date = getMonday(new Date());
  let schedule: WeeklySchedule | null = null;
  let loading = true;
  let error = '';

  // Estado da vista mensal — `monthLessons` cobre a grade inteira (gridStart..+41
  // dias), não só o mês. Recarrega quando muda monthDate.
  let monthDate: Date = new Date();
  let monthLessons: LessonList[] = [];
  let monthLoading = false;
  let monthError = '';
  // Token incremental pra evitar que uma resposta lenta sobrescreva o resultado
  // de um pedido mais novo. Usuário clicando rápido prev/next dispara várias
  // requisições; só a última deve atualizar o estado.
  let monthSeq = 0;
  // Dia selecionado quando o usuário pula do mês pra Dia. Também serve como
  // contexto pro botão "Voltar pro mês".
  let selectedDate: string | null = null;

  // Listas auxiliares para resolução de nomes
  let students: StudentList[] = [];
  let teachers: UserRead[] = [];

  $: isOwnerOrAdmin = $currentUser?.role === 'OWNER' || $currentUser?.role === 'ADMIN';

  // Dias da semana (seg → dom) para a semana atual
  $: weekDays = Array.from({ length: 7 }, (_, i) => {
    const d = new Date(weekMonday);
    d.setDate(d.getDate() + i);
    return d;
  });

  // Agrupa as aulas por dia (YYYY-MM-DD)
  $: lessonsByDay = (() => {
    const map: Record<string, LessonList[]> = {};
    if (!schedule) return map;
    for (const lesson of schedule.lessons) {
      const day = localDateKey(lesson.scheduled_at);
      if (!map[day]) map[day] = [];
      map[day].push(lesson);
    }
    // Ordena cada dia por horário
    for (const day in map) {
      map[day].sort((a, b) => a.scheduled_at.localeCompare(b.scheduled_at));
    }
    return map;
  })();

  // ---------------------------------------------------------------------------
  // Modal de detalhe / ações
  // ---------------------------------------------------------------------------

  let detailLesson: LessonList | null = null;
  // Membros da aula em grupo (carregado quando o detalhe abre e a aula tem group_id).
  // Inclui a própria lesson + outros alunos no mesmo slot. Vazio = aula individual.
  let groupMembers: LessonGroupMember[] = [];
  let groupLoading = false;

  // Toggle "Mostrar aulas canceladas" — persistido por navegador. Default off
  // pra não poluir o calendário. Quando ligado, canceladas aparecem em cinza
  // riscado e podem ser restauradas com novo horário.
  const SHOW_CANCELLED_KEY = 'bazarof_schedule_show_cancelled';
  let showCancelled = false;
  function readShowCancelled(): boolean {
    if (typeof localStorage === 'undefined') return false;
    try { return localStorage.getItem(SHOW_CANCELLED_KEY) === '1'; } catch { return false; }
  }
  async function toggleShowCancelled() {
    showCancelled = !showCancelled;
    if (typeof localStorage !== 'undefined') {
      try { localStorage.setItem(SHOW_CANCELLED_KEY, showCancelled ? '1' : '0'); } catch {}
    }
    await Promise.all([loadWeek(), loadMonth()]);
  }

  // Restaurar aula CANCELLED — form de novo horário no modal de detalhe.
  let restoreForm = { date: '', time: '', duration_minutes: '60' };
  let restoreSaving = false;
  let restoreError = '';
  // Estado do mini-form "adicionar mais aluno neste horário" no detalhe.
  let addingStudentId = '';
  let addingStudent = false;
  let addError = '';
  let cancelling = false;
  let completing = false;
  let cancelReason = '';
  let cancelScope: import('$lib/api/schedule').LessonScope = 'occurrence';
  let completeNotes = '';
  let completingNoShow = false;
  let updateSaving = false;
  let updateError = '';
  let updateForm = {
    date: '',
    time: '',
    duration_minutes: '60',
    lesson_type: 'online' as LessonType,
    online_link: '',
    apply_to: 'this_lesson' as RecurrenceApplyTo,
  };

  // ---------------------------------------------------------------------------
  // Modal: criar aula
  // ---------------------------------------------------------------------------

  let showCreate = false;
  let createError = '';
  let createInfo = '';
  // Datas puladas na recorrência, já com o motivo ("20/11/2026 19:00 — fora da disponibilidade do professor").
  let createSkipped: string[] = [];
  let createSaving = false;
  let createMode: 'single' | 'recurring' = 'single';
  let createForm = {
    student_id: '',
    teacher_id: '',
    lesson_type: 'online' as LessonType,
    date: '',
    time: '',
    duration_minutes: '60',
    online_link: '',
  };
  // Alunos extras pro modo "grupo/dupla/turma". Quando vazio, comportamento
  // antigo (1 aluno = lesson individual ou série regular). Quando >0,
  // dispara endpoint /lessons/group ou /lessons/group/recurring.
  let additionalStudentIds: number[] = [];

  let recurringForm = {
    weekdays: [] as number[],
    end_date: '',
    max_occurrences: '',
  };
  // Horários por dia — preenchido quando "Agenda fixa" tem múltiplos dias.
  // Chave = índice do dia (0=seg..6=dom), valor = string "HH:MM".
  let weekdayTimeMap: Record<number, string> = {};

  // Form de remarcação (no_show → rescheduled + nova aula)
  let rescheduleForm = { date: '', time: '', duration_minutes: '60', reason: '' };
  let rescheduleSaving = false;
  let rescheduleError = '';
  let showReschedule = false;

  // ---------------------------------------------------------------------------
  // Carga de dados
  // ---------------------------------------------------------------------------

  onMount(async () => {
    // Hidrata a vista a partir do localStorage (se válida); senão fica em 'month'.
    if (typeof localStorage !== 'undefined') {
      const saved = localStorage.getItem(VIEW_KEY);
      if (saved === 'month' || saved === 'week' || saved === 'day') view = saved;
    }
    showCancelled = readShowCancelled();
    // Carrega dados das duas vistas em paralelo — o usuário pode trocar a hora
    // que quiser e não precisa esperar a outra. Semana é só ~30 aulas, mês até
    // ~200; ambas baratas.
    await Promise.all([loadWeek(), loadMonth(), loadAuxiliary()]);
    const preselect = $page.url.searchParams.get('student_id');
    if (preselect && /^\d+$/.test(preselect)) {
      createForm.student_id = preselect;
      showCreate = true;
    }
  });

  async function loadWeek() {
    loading = true;
    error = '';
    try {
      schedule = await getWeeklySchedule(toISO(weekMonday), undefined, showCancelled);
    } catch (e: any) {
      error = e?.message ?? 'Erro ao carregar agenda.';
    } finally {
      loading = false;
    }
  }

  // Carrega as aulas que cabem na grade 6×7 do mês visível (gridStart .. +41 dias).
  // limit=200 é o teto do backend; cobre folgadamente um mês cheio. Se uma escola
  // estourar isso, mostro banner truncado em vez de paginar (decisão do plan).
  async function loadMonth() {
    const seq = ++monthSeq;
    monthLoading = true;
    monthError = '';
    try {
      const monthFirst = new Date(monthDate.getFullYear(), monthDate.getMonth(), 1);
      const gridStart = startOfGridWeek(monthFirst);
      const gridEnd = addDays(gridStart, 41);
      const page = await listLessons({
        from_date: toISODate(gridStart),
        to_date: toISODate(gridEnd),
        limit: 200,
      });
      // Descarta respostas que ficaram pra trás (usuário já navegou pra outro mês).
      if (seq !== monthSeq) return;
      // Toggle "Mostrar canceladas" controla se o mês exibe as canceladas
      // (em cinza riscado). Backend não filtra por status no listLessons
      // genérico, então a decisão fica client-side.
      monthLessons = showCancelled
        ? page.items
        : page.items.filter(l => l.status !== 'cancelled');
    } catch (e: any) {
      if (seq !== monthSeq) return;
      monthLessons = [];
      monthError = e?.message ?? 'Erro ao carregar agenda do mês.';
    } finally {
      if (seq === monthSeq) monthLoading = false;
    }
  }

  // Recarrega o mês sempre que monthDate mudar (navegação prev/next/today via
  // MonthNavigator). Guarda contra mount inicial onde loadMonth() já vai rodar.
  let monthDateInitialized = false;
  $: if (monthDate && monthDateInitialized) { loadMonth(); }
  $: if (monthDate && !monthDateInitialized) { monthDateInitialized = true; }

  async function loadAuxiliary() {
    try {
      const [stRes, teachRes] = await Promise.all([
        listStudents({ limit: 200 }),
        listUsers({ limit: 50 }),
      ]);
      students = stRes.items;
      teachers = teachRes.filter(u => ['TEACHER', 'OWNER', 'ADMIN'].includes(u.role));
    } catch { /* não crítico */ }
  }

  function prevWeek() { weekMonday = new Date(weekMonday.getTime() - 7 * 86400000); loadWeek(); }
  function nextWeek() { weekMonday = new Date(weekMonday.getTime() + 7 * 86400000); loadWeek(); }
  function goToday()  { weekMonday = getMonday(new Date()); loadWeek(); }

  // ---------------------------------------------------------------------------
  // Criar aula
  // ---------------------------------------------------------------------------

  function openCreate(day?: Date, time?: string) {
    const baseDate = day ?? new Date();
    const baseWeekday = jsWeekdayToApi(baseDate.getDay());

    createForm = {
      student_id: '',
      teacher_id: $currentUser?.role === 'TEACHER' ? String($currentUser.id) : '',
      lesson_type: 'online',
      date: toISO(baseDate),
      time: time ?? '09:00',
      duration_minutes: '60',
      online_link: '',
    };
    recurringForm = {
      weekdays: [baseWeekday],
      end_date: toISO(addMonths(baseDate, 6)),
      max_occurrences: '',
    };
    additionalStudentIds = [];
    createMode = 'single';
    createError = '';
    createInfo = '';
    createSkipped = [];
    weekdayTimeMap = {};
    showCreate = true;
  }

  // Default da "Data final" da agenda fixa:
  //   - Se o aluno tem contrato ACTIVE/SIGNED com valid_until → usa essa data
  //   - Caso contrário → 6 meses a partir do start_date
  // Refresca quando o aluno muda no select.
  async function refreshRecurringEndDate() {
    if (!createForm.student_id) return;
    const baseDate = createForm.date ? new Date(createForm.date + 'T00:00:00') : new Date();
    const fallback = toISO(addMonths(baseDate, 6));
    try {
      const contracts = (await listContracts({ student_id: Number(createForm.student_id) })).items;
      const vigent = contracts
        .filter((c) => (c.status === 'active' || c.status === 'signed') && c.valid_until)
        .sort((a, b) => (b.valid_until! > a.valid_until! ? 1 : -1));
      recurringForm.end_date = vigent[0]?.valid_until ?? fallback;
    } catch {
      recurringForm.end_date = fallback;
    }
  }

  function addMonths(d: Date, months: number): Date {
    const r = new Date(d);
    r.setMonth(r.getMonth() + months);
    return r;
  }

  async function handleCreate() {
    if (!createForm.student_id || !createForm.teacher_id || !createForm.date || !createForm.time) {
      createError = 'Preencha aluno, professor, data e horário.';
      return;
    }
    createSaving = true;
    createError = '';
    createInfo = '';
    createSkipped = [];
    try {
      // Lista consolidada dos alunos: o principal + os extras. Se tiver mais
      // de 1, vamos pelo endpoint atômico de grupo (dupla/turma).
      const allStudentIds = [Number(createForm.student_id), ...additionalStudentIds];
      const isGroup = allStudentIds.length > 1;

      if (createMode === 'single') {
        const scheduledAt = toLocalISO(createForm.date, createForm.time);
        if (isGroup) {
          await createGroupLessons({
            student_ids: allStudentIds,
            teacher_id: Number(createForm.teacher_id),
            lesson_type: createForm.lesson_type,
            scheduled_at: scheduledAt,
            duration_minutes: Number(createForm.duration_minutes),
            online_link: createForm.online_link || undefined,
          });
          createInfo = `Aula em grupo criada com ${allStudentIds.length} alunos.`;
        } else {
          await createLesson({
            student_id: Number(createForm.student_id),
            teacher_id: Number(createForm.teacher_id),
            lesson_type: createForm.lesson_type,
            scheduled_at: scheduledAt,
            duration_minutes: Number(createForm.duration_minutes),
            online_link: createForm.online_link || undefined,
          });
        }
      } else {
        if (!recurringForm.weekdays.length) {
          createError = 'Selecione ao menos um dia da semana para a agenda fixa.';
          createSaving = false;
          return;
        }
        if (!recurringForm.end_date && !recurringForm.max_occurrences) {
          createError = 'Informe data final ou quantidade máxima de aulas da recorrência.';
          createSaving = false;
          return;
        }

        // Se múltiplos dias e cada um tem horário diferente no weekdayTimeMap, usa weekday_times.
        // Caso contrário usa start_time único (horário do campo Data/Horário principal).
        const hasPerDayTimes = recurringForm.weekdays.length > 1
          && recurringForm.weekdays.every((d) => weekdayTimeMap[d]);
        const weekdayTimes: WeekdayTime[] | undefined = hasPerDayTimes
          ? recurringForm.weekdays.map((d) => ({ weekday: d, start_time: weekdayTimeMap[d] }))
          : undefined;

        // Série em grupo agora suporta weekday_times (horário por dia) —
        // mesma semântica da recorrência individual. Ex: turma sex 19h e
        // sáb 9h funciona normal.
        const resp = isGroup
          ? await createRecurringGroupLessons({
              student_ids: allStudentIds,
              teacher_id: Number(createForm.teacher_id),
              lesson_type: createForm.lesson_type,
              duration_minutes: Number(createForm.duration_minutes),
              online_link: createForm.online_link || undefined,
              weekdays: recurringForm.weekdays,
              start_date: createForm.date,
              end_date: recurringForm.end_date || undefined,
              ...(hasPerDayTimes
                ? { weekday_times: weekdayTimes }
                : { start_time: localTimeToUTC(createForm.time) }),
              max_occurrences: recurringForm.max_occurrences ? Number(recurringForm.max_occurrences) : undefined,
            })
          : await createRecurringLessons({
              student_id: Number(createForm.student_id),
              teacher_id: Number(createForm.teacher_id),
              lesson_type: createForm.lesson_type,
              duration_minutes: Number(createForm.duration_minutes),
              online_link: createForm.online_link || undefined,
              weekdays: recurringForm.weekdays,
              start_date: createForm.date,
              end_date: recurringForm.end_date || undefined,
              ...(hasPerDayTimes
                ? { weekday_times: weekdayTimes }
                : { start_time: localTimeToUTC(createForm.time) }),
              max_occurrences: recurringForm.max_occurrences ? Number(recurringForm.max_occurrences) : undefined,
            });

        const summary = isGroup
          ? `Série em grupo criada: ${resp.created_count} aula(s) (${allStudentIds.length} alunos × N semanas)`
            + (resp.skipped_count > 0 ? `, ${resp.skipped_count} data(s) pulada(s)` : '') + '.'
          : `Recorrência criada: ${resp.created_count} aula(s)`
            + (resp.skipped_count > 0 ? ` (${resp.skipped_count} data(s) pulada(s))` : '') + '.';
        createSkipped = resp.skipped_conflicts ?? [];
        if (resp.created_count <= 2 && resp.skipped_count === 0) {
          // Poucas aulas geradas e sem conflitos — provável que o range/dias foi muito curto.
          createInfo = `${summary} Verifique se a "Data final" cobre o período desejado.`;
        } else {
          createInfo = summary;
        }
      }
      if (createMode === 'single') {
        showCreate = false;
      }
      await Promise.all([loadWeek(), loadMonth()]);
    } catch (e: any) {
      createError = e?.message ?? 'Erro ao agendar aula.';
    } finally {
      createSaving = false;
    }
  }

  // ---------------------------------------------------------------------------
  // Cancelar aula
  // ---------------------------------------------------------------------------

  async function handleCancel() {
    if (!detailLesson) return;
    cancelling = true;
    try {
      await cancelLesson(detailLesson.id, cancelReason || undefined, false, cancelScope);
      detailLesson = null;
      cancelReason = '';
      cancelScope = 'occurrence';
      await Promise.all([loadWeek(), loadMonth()]);
    } catch (e: any) {
      alert(e?.message ?? 'Erro ao cancelar.');
    } finally {
      cancelling = false;
    }
  }

  // ---------------------------------------------------------------------------
  // Completar aula
  // ---------------------------------------------------------------------------

  async function handleComplete(noShow = false) {
    if (!detailLesson) return;
    completing = true;
    completingNoShow = noShow;
    try {
      await completeLesson(detailLesson.id, noShow ? 'no_show' : 'completed', completeNotes || undefined);
      detailLesson = null;
      completeNotes = '';
      await Promise.all([loadWeek(), loadMonth()]);
    } catch (e: any) {
      alert(e?.message ?? 'Erro ao concluir aula.');
    } finally {
      completing = false;
    }
  }

  // Envia o lembrete da aula pro próprio professor, pra ele conferir que o
  // horário sai correto antes de mandar pro aluno. Não loga em
  // NotificationLog. Só faz sentido em aulas SCHEDULED.
  let sendingTestReminder = false;
  async function handleSendTestReminder() {
    if (!detailLesson) return;
    sendingTestReminder = true;
    try {
      const res = await sendLessonReminderSelf(detailLesson.id);
      alert(res.sent
        ? `📨 Lembrete enviado para ${res.recipient}. Confira o horário no email.`
        : `Erro ao enviar: ${res.error ?? 'tente novamente'}`);
    } catch (e: any) {
      alert(e?.message ?? 'Erro ao enviar lembrete teste.');
    } finally {
      sendingTestReminder = false;
    }
  }

  let deleting = false;
  async function handleDelete() {
    if (!detailLesson) return;
    if (!confirm('Excluir esta aula permanentemente? Esta ação não pode ser desfeita.')) return;
    deleting = true;
    try {
      await deleteLesson(detailLesson.id);
      detailLesson = null;
      await Promise.all([loadWeek(), loadMonth()]);
    } catch (e: any) {
      alert(e?.message ?? 'Erro ao excluir aula.');
    } finally {
      deleting = false;
    }
  }

  async function handleUpdateLesson() {
    if (!detailLesson) return;

    updateSaving = true;
    updateError = '';
    try {
      const body = {
        scheduled_at: toLocalISO(updateForm.date, updateForm.time),
        duration_minutes: Number(updateForm.duration_minutes),
        lesson_type: updateForm.lesson_type,
        online_link: updateForm.online_link || undefined,
      };

      if (updateForm.apply_to === 'this_and_future') {
        await updateLessonSeries(detailLesson.id, {
          apply_to: 'this_and_future',
          ...body,
          online_link: updateForm.online_link || null,
        });
      } else {
        await updateLesson(detailLesson.id, body);
      }

      detailLesson = null;
      await Promise.all([loadWeek(), loadMonth()]);
    } catch (e: any) {
      updateError = e?.message ?? 'Erro ao atualizar aula.';
    } finally {
      updateSaving = false;
    }
  }

  // Reativo: true quando data/hora/duração mudaram no form de update.
  // Usado pra trocar o label do botão de "Salvar" pra "Reagendar" — deixa
  // claro pro professor que o efeito da ação é mover a aula, não só salvar.
  $: scheduleChanged = (() => {
    if (!detailLesson) return false;
    const orig = new Date(detailLesson.scheduled_at);
    const origDate = toISO(orig);
    const origTime = formatTimeForInput(detailLesson.scheduled_at);
    return updateForm.date !== origDate
        || updateForm.time !== origTime
        || updateForm.duration_minutes !== String(detailLesson.duration_minutes);
  })();

  // Restaura aula CANCELLED → SCHEDULED em novo horário, na mesma Lesson.id.
  async function handleRestoreLesson() {
    if (!detailLesson) return;
    restoreSaving = true;
    restoreError = '';
    try {
      await restoreLessonRescheduled(detailLesson.id, {
        scheduled_at: toLocalISO(restoreForm.date, restoreForm.time),
        duration_minutes: Number(restoreForm.duration_minutes),
      });
      detailLesson = null;
      await Promise.all([loadWeek(), loadMonth()]);
    } catch (e: any) {
      restoreError = e?.message ?? 'Erro ao restaurar aula.';
    } finally {
      restoreSaving = false;
    }
  }

  async function handleReschedule() {
    if (!detailLesson || !rescheduleForm.date || !rescheduleForm.time) return;
    rescheduleSaving = true;
    rescheduleError = '';
    try {
      await rescheduleLesson(detailLesson.id, {
        new_scheduled_at: toLocalISO(rescheduleForm.date, rescheduleForm.time),
        duration_minutes: Number(rescheduleForm.duration_minutes),
        reason: rescheduleForm.reason || undefined,
      });
      detailLesson = null;
      showReschedule = false;
      await Promise.all([loadWeek(), loadMonth()]);
    } catch (e: any) {
      rescheduleError = e?.message ?? 'Erro ao remarcar aula.';
    } finally {
      rescheduleSaving = false;
    }
  }

  async function openLessonDetail(lesson: LessonList) {
    detailLesson = lesson;
    cancelReason = '';
    cancelScope = 'occurrence';
    completeNotes = '';
    const lessonDate = new Date(lesson.scheduled_at);
    updateForm = {
      date: toISO(lessonDate),
      time: formatTimeForInput(lesson.scheduled_at),
      duration_minutes: String(lesson.duration_minutes),
      lesson_type: lesson.lesson_type,
      online_link: lesson.online_link ?? '',
      apply_to: 'this_lesson',
    };
    updateError = '';
    addingStudentId = '';
    addError = '';
    // Form de restauração começa com o horário original da aula cancelada
    // como sugestão de "voltar ao mesmo dia/hora" — professor edita pro novo.
    restoreForm = {
      date: toISO(lessonDate),
      time: formatTimeForInput(lesson.scheduled_at),
      duration_minutes: String(lesson.duration_minutes),
    };
    restoreError = '';
    showReschedule = false;
    rescheduleForm = { date: '', time: '', duration_minutes: String(lesson.duration_minutes), reason: '' };
    rescheduleError = '';
    // Carrega membros do grupo (se houver). Backend devolve [] se a aula
    // for individual, então o `length > 0` é o sinal de "é uma aula em grupo".
    groupMembers = [];
    if (lesson.group_id) {
      groupLoading = true;
      try {
        groupMembers = await listGroupMembers(lesson.id);
      } catch {
        groupMembers = [];
      } finally {
        groupLoading = false;
      }
    }
  }

  // Adiciona outro aluno no MESMO slot via endpoint atômico do backend.
  // O backend faz tudo numa transação: marca a aula original como grupo
  // (se ainda for individual) E cria a nova aula. Se algo falhar, rollback
  // total — sem estado intermediário "group_id setado mas sem outros membros".
  async function handleAddStudent() {
    if (!detailLesson || !addingStudentId) return;
    addingStudent = true;
    addError = '';
    try {
      const newLesson = await addStudentToGroup(detailLesson.id, {
        student_id: Number(addingStudentId),
      });
      // Backend já garantiu que detailLesson.group_id está setado se for 1ª
      // adição. Refletir localmente: detailLesson.group_id = detailLesson.id.
      if (!detailLesson.group_id) {
        detailLesson = { ...detailLesson, group_id: detailLesson.id };
      }
      groupMembers = await listGroupMembers(detailLesson.id);
      addingStudentId = '';
      await Promise.all([loadWeek(), loadMonth()]);
    } catch (e: any) {
      addError = e?.message ?? 'Erro ao adicionar aluno.';
    } finally {
      addingStudent = false;
    }
  }

  // Adiciona o aluno selecionado em TODAS as aulas futuras da série
  // recorrente da aula aberta. Útil quando turma já existe (12 semanas)
  // e novo aluno entra no meio do semestre — evita abrir cada slot
  // individualmente. Backend pula duplicatas e conflitos automaticamente.
  async function handleAddStudentToSeries() {
    if (!detailLesson || !addingStudentId) return;
    if (!detailLesson.recurrence_group_id) {
      addError = 'Esta aula não pertence a uma série recorrente.';
      return;
    }
    addingStudent = true;
    addError = '';
    try {
      const res = await addStudentToSeries(detailLesson.id, {
        student_id: Number(addingStudentId),
      });
      const parts: string[] = [];
      parts.push(`${res.added_count} aula(s) adicionada(s)`);
      if (res.skipped_duplicate_count > 0) parts.push(`${res.skipped_duplicate_count} já tinha o aluno`);
      if (res.skipped_conflict_count > 0) parts.push(`${res.skipped_conflict_count} com conflito`);
      alert(`✅ Série atualizada (${res.series_total} slots total): ${parts.join(' · ')}`);
      // Atualiza a lesson aberta (provavelmente virou grupo se era individual)
      if (!detailLesson.group_id) {
        detailLesson = { ...detailLesson, group_id: detailLesson.id };
      }
      groupMembers = await listGroupMembers(detailLesson.id);
      addingStudentId = '';
      await Promise.all([loadWeek(), loadMonth()]);
    } catch (e: any) {
      addError = e?.message ?? 'Erro ao adicionar aluno na série.';
    } finally {
      addingStudent = false;
    }
  }

  // ---------------------------------------------------------------------------
  // Helpers
  // ---------------------------------------------------------------------------

  function studentName(id: number) {
    return students.find(s => s.id === id)?.full_name ?? 'Aluno removido';
  }
  function teacherName(id: number) {
    if (id === $currentUser?.id) return $currentUser.full_name;
    return teachers.find(t => t.id === id)?.full_name ?? `Prof. #${id}`;
  }
  const formatTime = formatTimeSP;
function isToday(d: Date) {
    const today = new Date();
    return d.toDateString() === today.toDateString();
  }
  function isPast(iso: string) {
    return new Date(iso) < new Date();
  }

  function isLessThanOneHourAhead(iso: string) {
    const diff = new Date(iso).getTime() - Date.now();
    return diff >= 0 && diff < 60 * 60 * 1000;
  }

  function jsWeekdayToApi(day: number): number {
    return day === 0 ? 6 : day - 1;
  }

  function toggleRecurringWeekday(weekday: number) {
    if (recurringForm.weekdays.includes(weekday)) {
      recurringForm.weekdays = recurringForm.weekdays.filter((d) => d !== weekday);
    } else {
      recurringForm.weekdays = [...recurringForm.weekdays, weekday].sort((a, b) => a - b);
    }
  }

  function getMonthEnd(d: Date): Date {
    return new Date(d.getFullYear(), d.getMonth() + 1, 0);
  }

  // Mês/ano exibido no cabeçalho
  $: headerMonth = weekMonday.toLocaleDateString('pt-BR', { month: 'long', year: 'numeric' });

  // Vista de dia único para mobile — usa SP para não abrir dia errado às 21h SP (= 00h UTC)
  let mobileDayIndex = todayWeekdayIndexSP();

  // Vista de Dia: `dayDate` é independente de weekMonday quando o usuário pulou
  // da vista mensal (clique em qualquer dia). Quando entra direto na vista Dia
  // pelo toggle, segue weekDays[mobileDayIndex] como ponto de partida.
  let dayDate: Date | null = null;

  $: effectiveDay = dayDate ?? weekDays[mobileDayIndex];
  $: mobileDay = effectiveDay;
  $: mobileDayKey = effectiveDay ? toISO(effectiveDay) : '';
  // Em vista Dia (que pode estar fora da semana visível), uso monthLessons para
  // resolver, com fallback pra lessonsByDay da semana.
  $: dayLessons = effectiveDay
    ? (monthLessons.filter((l) => localDateKey(l.scheduled_at) === mobileDayKey)
        .sort((a, b) => a.scheduled_at.localeCompare(b.scheduled_at)))
    : [];
  $: mobileDayLessons = dayLessons.length > 0 ? dayLessons : (lessonsByDay[mobileDayKey] ?? []);
  $: dayBlocks = (schedule?.blocks ?? []).filter((b) => {
    const bStart = new Date(b.starts_at);
    const bEnd = new Date(b.ends_at);
    const dayStart = mobileDay ? new Date(mobileDay.toDateString()) : null;
    const dayEnd = dayStart ? new Date(dayStart.getTime() + 86400000) : null;
    return dayStart && dayEnd && bStart < dayEnd && bEnd > dayStart;
  });

  async function handleBlockRemove(block: TimeBlockRead) {
    if (!confirm(`Remover bloqueio "${block.reason ?? 'sem motivo'}"?`)) return;
    try {
      await deleteBlock(block.id);
      await loadWeek();
    } catch (e: any) {
      alert(e?.message ?? 'Erro ao remover bloqueio.');
    }
  }

  function handleTimelineSlotClick(time: string) {
    if (mobileDay) {
      openCreate(mobileDay, time);
    }
  }

  function mobilePrevDay() {
    if (dayDate) {
      const next = addDays(dayDate, -1);
      dayDate = next;
      // Cruzou mês? Atualiza monthDate pra que "Voltar pro mês" retorne ao mês
      // certo (e o calendário já esteja com os dados desse mês quando o usuário
      // voltar).
      if (next.getMonth() !== monthDate.getMonth() || next.getFullYear() !== monthDate.getFullYear()) {
        monthDate = next;
      }
    } else if (mobileDayIndex > 0) {
      mobileDayIndex -= 1;
    } else {
      prevWeek(); mobileDayIndex = 6;
    }
  }
  function mobileNextDay() {
    if (dayDate) {
      const next = addDays(dayDate, 1);
      dayDate = next;
      if (next.getMonth() !== monthDate.getMonth() || next.getFullYear() !== monthDate.getFullYear()) {
        monthDate = next;
      }
    } else if (mobileDayIndex < 6) {
      mobileDayIndex += 1;
    } else {
      nextWeek(); mobileDayIndex = 0;
    }
  }

  function onMonthDayClick(date: string) {
    selectedDate = date;
    dayDate = new Date(date + 'T00:00:00');
    setView('day');
  }

  function backToMonth() {
    dayDate = null;
    setView('month');
  }

  // Borda esquerda colorida por tipo de aula — sobreposta às cores de status.
  // Usa `!` (important modifier Tailwind v3.3+) para garantir que a cor do
  // tipo prevalece sobre o shorthand `border-{status-color}` que afeta todos
  // os lados. Apenas o left recebe 4px; os demais lados herdam o 1px do status.
  const TYPE_BORDER: Record<string, string> = {
    presential:   '!border-l-4 !border-l-purple-400',
    online:       '!border-l-4 !border-l-blue-400',
    conversation: '!border-l-4 !border-l-teal-400',
    trial:        '!border-l-4 !border-l-amber-400',
  };

  function formatTimeForInput(iso: string): string {
    const d = new Date(iso);
    const hh = String(d.getHours()).padStart(2, '0');
    const mm = String(d.getMinutes()).padStart(2, '0');
    return `${hh}:${mm}`;
  }
</script>

<svelte:head><title>Agenda — Bazarof</title></svelte:head>

<!-- Modelo Relatórios: raiz cresce natural. Em md+ a grade semanal interna mantém
     seu próprio scroll via altura explícita (calc) — sem depender deste pai. -->
<div class="flex flex-col">

  <!-- Cabeçalho: toggle de vista + navegação contextual + botão Agendar -->
  <div class="flex flex-shrink-0 flex-wrap items-center justify-between gap-3 border-b border-gray-100 bg-white px-4 py-3 md:px-6 md:py-4">
    <!-- Segmented control Mês / Semana / Dia (independente de breakpoint). -->
    <div class="inline-flex rounded-lg border border-gray-200 bg-white p-0.5 text-xs">
      {#each VIEW_OPTIONS as opt (opt.v)}
        <button type="button"
          on:click={() => setView(opt.v)}
          class="rounded-md px-3 py-1.5 font-medium transition
                 {view === opt.v ? 'bg-blue-600 text-white' : 'text-gray-600 hover:bg-gray-50'}"
          aria-pressed={view === opt.v}>{opt.label}</button>
      {/each}
    </div>

    <!-- Navegação contextual conforme a vista. Semana e Dia continuam usando os
         controles legados (prev/Hoje/next + label). Mês delega ao MonthNavigator
         que gerencia monthDate + dispara loadMonth via reativo. -->
    {#if view === 'week'}
      <div class="flex items-center gap-3">
        <div class="flex items-center rounded-lg border border-gray-200 bg-white">
          <button on:click={prevWeek} class="rounded-l-lg px-3 py-2 text-gray-500 hover:bg-gray-50 transition" aria-label="Semana anterior">
            <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
              <path stroke-linecap="round" stroke-linejoin="round" d="M15 19l-7-7 7-7"/>
            </svg>
          </button>
          <button on:click={goToday} class="border-x border-gray-200 px-3 py-2 text-sm text-gray-600 hover:bg-gray-50 transition">Hoje</button>
          <button on:click={nextWeek} class="rounded-r-lg px-3 py-2 text-gray-500 hover:bg-gray-50 transition" aria-label="Próxima semana">
            <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
              <path stroke-linecap="round" stroke-linejoin="round" d="M9 5l7 7-7 7"/>
            </svg>
          </button>
        </div>
        <p class="text-sm font-semibold capitalize text-gray-700">{headerMonth}</p>
      </div>
    {:else if view === 'month'}
      <MonthNavigator bind:monthDate />
    {/if}
    <!-- Para 'day', a navegação prev/next/Hoje está embutida no próprio bloco
         abaixo (mobilePrevDay/mobileNextDay), pra evitar conflito visual. -->

    <div class="hidden items-center gap-2 sm:flex">
      <a
        href="/app/schedule/availability"
        class="flex items-center gap-1.5 rounded-lg border border-gray-200 bg-white px-3 py-2 text-sm font-medium text-gray-600 hover:bg-gray-50 transition"
      >
        <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
          <path stroke-linecap="round" stroke-linejoin="round" d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z"/>
        </svg>
        Disponibilidade
      </a>
      <!-- Toggle pra revelar canceladas no calendário (semana e mês). Permite
           que o professor encontre uma aula cancelada e restaure em novo
           horário sem precisar criar do zero. Default off, persiste em
           localStorage. -->
      <button
        type="button"
        on:click={toggleShowCancelled}
        aria-pressed={showCancelled}
        class="flex items-center gap-1.5 rounded-lg border px-3 py-2 text-sm font-medium transition
               {showCancelled
                 ? 'border-blue-200 bg-blue-50 text-blue-700 hover:bg-blue-100'
                 : 'border-gray-200 bg-white text-gray-600 hover:bg-gray-50'}"
      >
        <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
          {#if showCancelled}
            <path stroke-linecap="round" stroke-linejoin="round" d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z"/>
            <path stroke-linecap="round" stroke-linejoin="round" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"/>
          {:else}
            <path stroke-linecap="round" stroke-linejoin="round" d="M13.875 18.825A10.05 10.05 0 0112 19c-4.478 0-8.268-2.943-9.543-7a9.97 9.97 0 011.563-3.029m5.858.908a3 3 0 114.243 4.243M9.878 9.878l4.242 4.242M9.878 9.878L3 3m6.878 6.878L21 21"/>
          {/if}
        </svg>
        {showCancelled ? 'Ocultar canceladas' : 'Mostrar canceladas'}
      </button>
      <button
        on:click={() => openCreate()}
        class="flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 transition"
      >
        <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
          <path stroke-linecap="round" stroke-linejoin="round" d="M12 4v16m8-8H4"/>
        </svg>
        Agendar aula
      </button>
    </div>
  </div>

  <!-- Vista Mês — calendário 6×7 com dots por status -->
  {#if view === 'month'}
    <div class="p-4 md:p-6">
      <CapacityPanel
        fromDate={toISODate(new Date(monthDate.getFullYear(), monthDate.getMonth(), 1))}
        toDate={toISODate(new Date(monthDate.getFullYear(), monthDate.getMonth() + 1, 0))}
        {isOwnerOrAdmin}
      />
      {#if monthError}
        <div class="mb-3 rounded-lg bg-red-50 px-3 py-2.5 text-sm text-red-700 ring-1 ring-red-200">
          {monthError} <button type="button" class="font-semibold underline" on:click={loadMonth}>Tentar novamente</button>
        </div>
      {/if}
      {#if monthLoading && monthLessons.length === 0}
        <div class="flex items-center justify-center py-12">
          <div class="h-6 w-6 animate-spin rounded-full border-3 border-blue-600 border-t-transparent"></div>
        </div>
      {:else}
        <MonthCalendarGrid {monthDate} lessons={monthLessons} {selectedDate}
          on:dayClick={(e) => onMonthDayClick(e.detail.date)} />
      {/if}
    </div>
  {/if}

  <!-- Vista Dia — disponível em todos os breakpoints (via toggle).
       Cresce natural; scroll é page-level (evita travar em landscape).
       Quando o usuário pulou do Mês (dayDate definido), mostra botão
       "Voltar pro mês". -->
  {#if view === 'day'}
  <div class="flex flex-col">
    {#if dayDate}
      <div class="flex flex-shrink-0 items-center justify-between border-b border-gray-100 bg-white px-4 py-2 text-xs">
        <button on:click={backToMonth}
          class="flex items-center gap-1 rounded-md px-2 py-1 font-medium text-blue-600 hover:bg-blue-50 transition">
          <svg class="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M15 19l-7-7 7-7"/>
          </svg>
          Voltar pro mês
        </button>
      </div>
    {/if}
    {#if loading}
      <div class="flex flex-1 items-center justify-center">
        <div class="h-8 w-8 animate-spin rounded-full border-4 border-blue-600 border-t-transparent"></div>
      </div>
    {:else if error}
      <div class="flex flex-1 items-center justify-center text-sm text-red-500">{error}</div>
    {:else if mobileDay}
      <!-- Navegação dia -->
      <div class="flex flex-shrink-0 items-center justify-between border-b border-gray-100 bg-white px-4 py-3">
        <button on:click={mobilePrevDay} aria-label="Dia anterior" class="rounded-lg p-2 text-gray-500 hover:bg-gray-100 transition">
          <svg class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M15 19l-7-7 7-7"/>
          </svg>
        </button>
        <div class="text-center">
          <!-- Deriva o weekday do dia exibido (não do índice da semana atual) — vindo
               do Mês, o usuário pode estar num dia fora da semana visível na nav. -->
          <p class="text-xs font-semibold uppercase tracking-wider text-gray-400">{WEEKDAY_SHORT[jsWeekdayToApi(mobileDay.getDay())]}</p>
          <p class="text-xl font-bold {isToday(mobileDay) ? 'text-blue-600' : 'text-gray-800'}">
            {mobileDay.getDate()} de {mobileDay.toLocaleDateString('pt-BR', { month: 'long' })}
            {#if isToday(mobileDay)}<span class="ml-1.5 rounded-full bg-blue-100 px-2 py-0.5 text-xs font-semibold text-blue-600">hoje</span>{/if}
          </p>
        </div>
        <button on:click={mobileNextDay} aria-label="Próximo dia" class="rounded-lg p-2 text-gray-500 hover:bg-gray-100 transition">
          <svg class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M9 5l7 7-7 7"/>
          </svg>
        </button>
      </div>

      <!-- Timeline do dia (grade horária 8h–22h) -->
      <div class="flex-1 overflow-y-auto">
        <DayTimeline
          lessons={mobileDayLessons}
          blocks={dayBlocks}
          date={mobileDay}
          studentName={studentName}
          onLessonClick={openLessonDetail}
          onSlotClick={handleTimelineSlotClick}
          onBlockRemove={handleBlockRemove}
          isOwnerOrAdmin={isOwnerOrAdmin}
        />
      </div>
    {/if}
  </div>
  {/if}

  <!-- Grade semanal — só na vista Semana, em todos os tamanhos.
       Altura explícita preserva scroll interno em md+. Em <md a grade rola
       horizontal (overflow-x-auto). 220px = header app + breadcrumb +
       barra de navegação semanal. -->
  {#if view === 'week'}
  <div class="flex overflow-x-auto overflow-y-auto md:h-[calc(100vh-220px)]">
    {#if loading}
      <div class="flex flex-1 items-center justify-center">
        <div class="h-8 w-8 animate-spin rounded-full border-4 border-blue-600 border-t-transparent"></div>
      </div>
    {:else if error}
      <div class="flex flex-1 items-center justify-center text-sm text-red-500">{error}</div>
    {:else}
      <div class="flex min-w-full gap-px bg-gray-100">
        {#each weekDays as day, i}
          {@const dayKey = toISO(day)}
          {@const dayLessons = lessonsByDay[dayKey] ?? []}
          <div class="flex min-h-full min-w-[100px] flex-1 flex-col bg-white">

            <!-- Cabeçalho do dia -->
            <div class="flex-shrink-0 border-b border-gray-100 px-3 py-2.5 {isToday(day) ? 'bg-blue-50' : ''}">
              <p class="text-xs font-semibold {isToday(day) ? 'text-blue-600' : 'text-gray-400'}">{WEEKDAY_SHORT[i]}</p>
              <p class="text-lg font-bold {isToday(day) ? 'text-blue-700' : 'text-gray-800'}">{day.getDate()}</p>
            </div>

            <!-- Aulas do dia -->
            <div class="flex-1 space-y-1.5 p-2">
              {#each dayLessons as lesson (lesson.id)}
                <button
                  on:click={() => openLessonDetail(lesson)}
                  class="w-full rounded-lg p-2 text-left transition hover:shadow-md
                         {TYPE_BORDER[lesson.lesson_type] ?? ''}
                         {lesson.status === 'scheduled'   ? 'bg-blue-50 border border-blue-100' :
                          lesson.status === 'completed'   ? 'bg-green-50 border border-green-100' :
                          lesson.status === 'no_show'     ? 'bg-red-50 border border-red-100' :
                          lesson.status === 'rescheduled' ? 'bg-orange-50 border border-orange-100' :
                                                            'bg-gray-50 border border-gray-200 opacity-60'}"
                >
                  <p class="text-xs font-semibold {lesson.status === 'scheduled'   ? 'text-blue-700' :
                                                    lesson.status === 'completed'   ? 'text-green-700' :
                                                    lesson.status === 'no_show'     ? 'text-red-600' :
                                                    lesson.status === 'rescheduled' ? 'text-orange-600' :
                                                                                      'text-gray-500 line-through'}">
                    {formatTime(lesson.scheduled_at)}
                    <span class="font-normal">· {lesson.duration_minutes}min</span>
                  </p>
                  <p class="mt-0.5 truncate text-xs font-medium {lesson.status === 'cancelled' ? 'text-gray-500 line-through' : 'text-gray-800'}">{studentName(lesson.student_id)}</p>
                  <p class="truncate text-xs text-gray-400">
                    {lesson.status === 'cancelled'   ? 'Cancelada · clique pra restaurar' :
                     lesson.status === 'rescheduled' ? 'Remarcada · ' + LESSON_TYPE_LABELS[lesson.lesson_type] :
                     LESSON_TYPE_LABELS[lesson.lesson_type]}
                  </p>
                </button>
              {/each}

              <!-- Botão rápido de agendamento no dia -->
              <button
                on:click={() => openCreate(day)}
                class="flex w-full items-center justify-center gap-1 rounded-lg border border-dashed border-gray-200 py-2 text-xs text-gray-300 hover:border-blue-300 hover:text-blue-400 transition"
              >
                <svg class="h-3 w-3" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                  <path stroke-linecap="round" stroke-linejoin="round" d="M12 4v16m8-8H4"/>
                </svg>
                Aula
              </button>
            </div>

          </div>
        {/each}
      </div>
    {/if}
  </div>
  {/if}

</div>

<!-- =========================================================================
     Modal: detalhe da aula
     ========================================================================= -->
{#if detailLesson}
  {@const lesson = detailLesson}
  <!-- Mobile (<sm): full-screen com header fixo + body scrollável.
       Desktop (sm+): flutuante centralizado. -->
  <div class="fixed inset-0 z-50 flex items-end justify-center bg-black/40 sm:items-center sm:p-4">
    <div class="flex h-[100dvh] w-full flex-col overflow-hidden bg-white shadow-2xl
                sm:h-auto sm:max-h-[90dvh] sm:max-w-sm sm:rounded-2xl">

      <!-- Header (fixo) -->
      <div class="flex flex-shrink-0 items-start justify-between border-b border-gray-100 px-6 py-4">
        <div>
          <h2 class="font-semibold text-gray-900">{studentName(lesson.student_id)}</h2>
          <p class="text-xs text-gray-500">
            {new Date(lesson.scheduled_at).toLocaleDateString('pt-BR', { weekday: 'long', day: '2-digit', month: 'long' })}
            · {formatTime(lesson.scheduled_at)} · {lesson.duration_minutes}min
          </p>
        </div>
        <button on:click={() => { detailLesson = null; showReschedule = false; }} class="text-gray-400 hover:text-gray-600 transition">
          <svg class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12"/>
          </svg>
        </button>
      </div>

      <!-- Body (scrollável) -->
      <div class="flex-1 space-y-4 overflow-y-auto p-6">
        <!-- Info -->
        <div class="space-y-1.5">
          {#each [
            ['Tipo', LESSON_TYPE_LABELS[lesson.lesson_type]],
            ['Professor', teacherName(lesson.teacher_id)],
            ['Status', LESSON_STATUS_LABELS[lesson.status]],
          ] as [label, value]}
            <div class="flex justify-between text-sm">
              <span class="text-gray-400">{label}</span>
              <span class="font-medium text-gray-800">{value}</span>
            </div>
          {/each}
          {#if lesson.online_link}
            <div class="flex justify-between text-sm">
              <span class="text-gray-400">Link</span>
              <a href={lesson.online_link} target="_blank" rel="noopener noreferrer"
                class="font-medium text-blue-600 hover:text-blue-800 transition">Abrir</a>
            </div>
          {/if}
        </div>

        <!-- Bloco "Aula em grupo": lista de membros + adicionar aluno.
             Mostra sempre que a aula é editável (scheduled); permite criar grupo
             on-the-fly mesmo quando a aula nasceu individual. -->
        {#if lesson.status === 'scheduled'}
          <div class="space-y-2 border-t border-gray-100 pt-4">
            <div class="flex items-center justify-between">
              <p class="text-xs font-semibold text-gray-500">
                {groupMembers.length > 0 ? `Alunos neste horário (${groupMembers.length})` : 'Adicionar mais alunos neste horário'}
              </p>
              {#if groupLoading}
                <span class="text-xs text-gray-400">carregando…</span>
              {/if}
            </div>

            {#if groupMembers.length > 0}
              <!-- Lista de membros: nome + status. Cada um tem fatura/lembrete
                   próprios (modelo 1:1 preservado) — pra cancelar/concluir
                   individualmente, o professor abre cada aula separada. -->
              <ul class="divide-y divide-gray-50 rounded-lg border border-gray-100">
                {#each groupMembers as m}
                  <li class="flex items-center justify-between px-3 py-2 text-sm">
                    <span class="truncate text-gray-700">{m.student_name}</span>
                    <span class="ml-2 shrink-0 rounded-full px-2 py-0.5 text-xs {LESSON_STATUS_COLORS[m.status]}">
                      {LESSON_STATUS_LABELS[m.status]}
                    </span>
                  </li>
                {/each}
              </ul>
            {/if}

            <!-- Mini-form: select + botão(ões).
                 Aula avulsa: 1 botão "+ Adicionar". Endpoint /group/add-student.
                 Aula de série: 2 botões — "Só esta aula" + "Toda a série" —
                 deixa o professor decidir o escopo. Endpoints diferentes. -->
            <div class="flex items-center gap-2">
              <select bind:value={addingStudentId}
                class="flex-1 rounded-lg border border-gray-200 px-3 py-2 text-xs focus:border-blue-500 focus:outline-none">
                <option value="">Selecione um aluno…</option>
                {#each students.filter(s => !groupMembers.some(m => m.student_id === s.id) && s.id !== lesson.student_id) as s}
                  <option value={String(s.id)}>{s.full_name}</option>
                {/each}
              </select>
              {#if !lesson.recurrence_group_id}
                <button type="button"
                  on:click={handleAddStudent}
                  disabled={!addingStudentId || addingStudent}
                  class="rounded-lg bg-blue-600 px-3 py-2 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-50 transition">
                  {addingStudent ? 'Adicionando…' : '+ Adicionar'}
                </button>
              {/if}
            </div>

            {#if lesson.recurrence_group_id}
              <!-- Aula é parte de série: 2 botões pra escolher escopo -->
              <div class="grid grid-cols-2 gap-2">
                <button type="button"
                  on:click={handleAddStudent}
                  disabled={!addingStudentId || addingStudent}
                  class="rounded-lg border border-blue-200 bg-blue-50 px-3 py-2 text-xs font-medium text-blue-700 hover:bg-blue-100 disabled:opacity-50 transition">
                  {addingStudent ? '…' : 'Só nesta aula'}
                </button>
                <button type="button"
                  on:click={handleAddStudentToSeries}
                  disabled={!addingStudentId || addingStudent}
                  class="rounded-lg bg-blue-600 px-3 py-2 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-50 transition">
                  {addingStudent ? '…' : '🔁 Toda a série'}
                </button>
              </div>
              <p class="text-xs text-gray-400">
                "Toda a série" adiciona o aluno em <strong>todas as aulas futuras</strong>
                desta recorrência. Slots com conflito são pulados.
              </p>
            {/if}

            {#if addError}
              <p class="rounded-lg bg-red-50 px-3 py-2 text-xs text-red-600">{addError}</p>
            {/if}
            {#if groupMembers.length === 0 && !lesson.recurrence_group_id}
              <p class="text-xs text-gray-400">
                Cria uma dupla ou turma: cada aluno tem sua fatura e lembrete próprios,
                mas dividem o slot na agenda do professor.
              </p>
            {/if}
          </div>
        {/if}

        <!-- Ações (só para aulas agendadas) -->
        {#if lesson.status === 'scheduled'}
          <div class="space-y-2 border-t border-gray-100 pt-4">
            <p class="text-xs font-semibold text-gray-500">Alterar aula</p>
            {#if updateError}
              <p class="rounded-lg bg-red-50 px-3 py-2 text-xs text-red-600">{updateError}</p>
            {/if}
            <div class="grid grid-cols-2 gap-2">
              <input
                type="date"
                bind:value={updateForm.date}
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-xs focus:border-blue-500 focus:outline-none"
              />
              <input
                type="time"
                bind:value={updateForm.time}
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-xs focus:border-blue-500 focus:outline-none"
              />
            </div>
            <div class="grid grid-cols-2 gap-2">
              <select
                bind:value={updateForm.duration_minutes}
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-xs focus:border-blue-500 focus:outline-none"
              >
                <option value="30">30 min</option>
                <option value="45">45 min</option>
                <option value="60">60 min</option>
              </select>
              <select
                bind:value={updateForm.lesson_type}
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-xs focus:border-blue-500 focus:outline-none"
              >
                {#each Object.entries(LESSON_TYPE_LABELS) as [val, lbl]}<option value={val}>{lbl}</option>{/each}
              </select>
            </div>
            <input
              type="url"
              bind:value={updateForm.online_link}
              placeholder="Link da aula (opcional)"
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-xs focus:border-blue-500 focus:outline-none"
            />

            {#if lesson.recurrence_group_id}
              <div>
                <p class="mb-1 block text-xs font-semibold text-gray-600">Aplicar alteração em</p>
                <select
                  bind:value={updateForm.apply_to}
                  class="w-full rounded-lg border border-gray-200 px-3 py-2 text-xs focus:border-blue-500 focus:outline-none"
                >
                  <option value="this_lesson">Somente esta aula</option>
                  <option value="this_and_future">Esta e próximas da série</option>
                </select>
              </div>
            {/if}

            <button
              on:click={handleUpdateLesson}
              disabled={updateSaving}
              class="flex w-full items-center justify-center gap-1.5 rounded-lg bg-blue-600 px-3 py-2 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-60 transition"
            >
              {#if updateSaving}
                <span class="h-3 w-3 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
              {/if}
              {scheduleChanged ? 'Reagendar' : 'Salvar alterações'}
            </button>
          </div>

          {#if isPast(lesson.scheduled_at)}
            <!-- Aula já passou: pode completar ou marcar falta -->
            <div class="space-y-2 border-t border-gray-100 pt-4">
              <p class="text-xs font-semibold text-gray-500">Registrar resultado</p>
              <textarea
                bind:value={completeNotes}
                placeholder="Notas da aula (opcional)"
                rows="2"
                class="w-full resize-none rounded-lg border border-gray-200 px-3 py-2 text-xs focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
              ></textarea>
              <div class="flex gap-2">
                <button
                  on:click={() => handleComplete(false)}
                  disabled={completing}
                  class="flex flex-1 items-center justify-center gap-1.5 rounded-lg bg-green-600 px-3 py-2 text-xs font-semibold text-white hover:bg-green-700 disabled:opacity-60 transition"
                >
                  {#if completing && !completingNoShow}
                    <span class="h-3 w-3 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
                  {/if}
                  Realizada
                </button>
                <button
                  on:click={() => handleComplete(true)}
                  disabled={completing}
                  class="flex flex-1 items-center justify-center gap-1.5 rounded-lg bg-red-100 px-3 py-2 text-xs font-semibold text-red-700 hover:bg-red-200 disabled:opacity-60 transition"
                >
                  {#if completing && completingNoShow}
                    <span class="h-3 w-3 animate-spin rounded-full border-2 border-red-600 border-t-transparent"></span>
                  {/if}
                  Falta do aluno
                </button>
              </div>
            </div>
          {/if}

          <!-- Testar lembrete — envia o email pro próprio usuário pra conferir
               se o horário sai correto antes de mandar pro aluno. -->
          {#if lesson.status === 'scheduled'}
            <div class="space-y-2 border-t border-gray-100 pt-4">
              <p class="text-xs font-semibold text-gray-500">Conferir lembrete</p>
              <button
                type="button"
                on:click={handleSendTestReminder}
                disabled={sendingTestReminder}
                class="w-full inline-flex items-center justify-center gap-2 rounded-lg border border-blue-200 bg-blue-50 px-3 py-2 text-sm font-medium text-blue-700 hover:bg-blue-100 disabled:opacity-50 transition"
              >
                {#if sendingTestReminder}
                  <span class="h-3 w-3 animate-spin rounded-full border-2 border-blue-600 border-t-transparent"></span>
                  Enviando…
                {:else}
                  📨 Enviar lembrete teste pro meu email
                {/if}
              </button>
              <p class="text-xs text-gray-500">
                Manda o lembrete dessa aula pro seu email — útil pra conferir
                que o horário sai correto antes do aluno receber.
              </p>
            </div>
          {/if}

          <!-- Cancelar (sempre disponível para scheduled) -->
          <div class="space-y-2 {isPast(lesson.scheduled_at) ? '' : 'border-t border-gray-100 pt-4'}">
            {#if !isPast(lesson.scheduled_at)}
              <p class="text-xs font-semibold text-gray-500">Cancelar aula</p>
            {/if}
            {#if isLessThanOneHourAhead(lesson.scheduled_at) && !isOwnerOrAdmin}
              <p class="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-700 ring-1 ring-amber-200">
                Cancelamento não permitido — falta menos de 1 hora para a aula.
              </p>
            {:else}
              <input
                type="text"
                bind:value={cancelReason}
                placeholder="Motivo do cancelamento (opcional)"
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-xs focus:border-red-400 focus:outline-none focus:ring-1 focus:ring-red-300"
              />
              {#if lesson.recurrence_group_id || lesson.group_id}
                <ScopeSelector
                  hasGroup={!!lesson.group_id}
                  hasSeries={!!lesson.recurrence_group_id}
                  bind:value={cancelScope}
                  on:change={(e) => cancelScope = e.detail}
                />
              {/if}
              <button
                on:click={handleCancel}
                disabled={cancelling}
                class="flex w-full items-center justify-center gap-1.5 rounded-lg border border-red-200 px-3 py-2 text-xs font-semibold text-red-600 hover:bg-red-50 disabled:opacity-60 transition"
              >
                {#if cancelling}
                  <span class="h-3 w-3 animate-spin rounded-full border-2 border-red-400 border-t-transparent"></span>
                {/if}
                Cancelar aula
              </button>
            {/if}
          </div>
        {/if}

        {#if lesson.status === 'no_show'}
          <!-- Aula falta: botão para remarcar (fluxo único no_show → rescheduled + nova aula) -->
          <div class="space-y-2 border-t border-gray-100 pt-4">
            {#if !showReschedule}
              <button
                type="button"
                on:click={() => { showReschedule = true; }}
                class="flex w-full items-center justify-center gap-1.5 rounded-lg bg-orange-500 px-3 py-2 text-xs font-semibold text-white hover:bg-orange-600 transition"
              >
                Remarcar aula
              </button>
            {:else}
              <p class="text-xs font-semibold text-gray-500">Nova data para a aula</p>
              {#if rescheduleError}
                <p class="rounded-lg bg-red-50 px-3 py-2 text-xs text-red-600">{rescheduleError}</p>
              {/if}
              <div class="grid grid-cols-2 gap-2">
                <input type="date" bind:value={rescheduleForm.date}
                  class="w-full rounded-lg border border-gray-200 px-3 py-2 text-xs focus:border-orange-400 focus:outline-none"/>
                <input type="time" bind:value={rescheduleForm.time}
                  class="w-full rounded-lg border border-gray-200 px-3 py-2 text-xs focus:border-orange-400 focus:outline-none"/>
              </div>
              <select bind:value={rescheduleForm.duration_minutes}
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-xs focus:border-orange-400 focus:outline-none">
                <option value="30">30 min</option>
                <option value="45">45 min</option>
                <option value="60">60 min</option>
              </select>
              <input type="text" bind:value={rescheduleForm.reason}
                placeholder="Motivo da remarcação (opcional)"
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-xs focus:border-orange-400 focus:outline-none"/>
              <div class="flex gap-2">
                <button type="button" on:click={() => { showReschedule = false; rescheduleError = ''; }}
                  class="flex-1 rounded-lg border border-gray-200 px-3 py-2 text-xs text-gray-600 hover:bg-gray-50 transition">
                  Cancelar
                </button>
                <button
                  type="button"
                  on:click={handleReschedule}
                  disabled={rescheduleSaving || !rescheduleForm.date || !rescheduleForm.time}
                  class="flex flex-1 items-center justify-center gap-1.5 rounded-lg bg-orange-500 px-3 py-2 text-xs font-semibold text-white hover:bg-orange-600 disabled:opacity-60 transition"
                >
                  {#if rescheduleSaving}
                    <span class="h-3 w-3 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
                  {/if}
                  Confirmar remarcação
                </button>
              </div>
            {/if}
          </div>
        {/if}

        {#if lesson.status === 'cancelled'}
          <!-- Aula cancelada: oferece restaurar em novo horário em vez de
               obrigar criar nova lesson do zero. Preserva Lesson.id,
               vínculo com aluno, group_id e recurrence_group_id. -->
          <div class="space-y-2 border-t border-gray-100 pt-4">
            <p class="text-xs font-semibold text-gray-500">Restaurar com novo horário</p>
            <p class="text-xs text-gray-400">
              Reativa esta aula no horário escolhido. Útil quando o aluno cancelou
              mas vai remarcar — mantém o vínculo original.
            </p>
            {#if restoreError}
              <p class="rounded-lg bg-red-50 px-3 py-2 text-xs text-red-600">{restoreError}</p>
            {/if}
            <div class="grid grid-cols-2 gap-2">
              <input type="date" bind:value={restoreForm.date}
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-xs focus:border-blue-500 focus:outline-none"/>
              <input type="time" bind:value={restoreForm.time}
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-xs focus:border-blue-500 focus:outline-none"/>
            </div>
            <select bind:value={restoreForm.duration_minutes}
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-xs focus:border-blue-500 focus:outline-none">
              <option value="30">30 min</option>
              <option value="45">45 min</option>
              <option value="60">60 min</option>
            </select>
            <button
              on:click={handleRestoreLesson}
              disabled={restoreSaving || !restoreForm.date || !restoreForm.time}
              class="flex w-full items-center justify-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-2 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-60 transition"
            >
              {#if restoreSaving}
                <span class="h-3 w-3 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
              {/if}
              ↻ Restaurar nesta data
            </button>
          </div>
        {/if}

        {#if isOwnerOrAdmin}
          <div class="border-t border-gray-100 pt-4">
            <button
              type="button"
              on:click={handleDelete}
              disabled={deleting}
              class="flex w-full items-center justify-center gap-1.5 rounded-lg border border-red-200 px-3 py-2 text-xs font-semibold text-red-600 hover:bg-red-50 disabled:opacity-60 transition"
            >
              {#if deleting}
                <span class="h-3 w-3 animate-spin rounded-full border-2 border-red-400 border-t-transparent"></span>
              {/if}
              Excluir permanentemente
            </button>
          </div>
        {/if}

      </div>
    </div>
  </div>
{/if}

<!-- =========================================================================
     Modal: agendar nova aula
     ========================================================================= -->
{#if showCreate}
  <!-- Mobile (<sm): full-screen (bottom-anchored). Desktop (sm+): flutuante centralizado.
       Estrutura flex column garante que header + footer fiquem fixos e só o body role
       — resolve travamento em mobile landscape (412px de altura). -->
  <div class="fixed inset-0 z-50 flex items-end justify-center bg-black/40 sm:items-center sm:p-4">
    <form on:submit|preventDefault={handleCreate}
      class="flex h-[100dvh] w-full flex-col overflow-hidden bg-white shadow-2xl
             sm:h-auto sm:max-h-[90dvh] sm:max-w-md sm:rounded-2xl">

      <!-- Header (fixo) -->
      <div class="flex flex-shrink-0 items-center justify-between border-b border-gray-100 px-6 py-4">
        <h2 class="font-semibold text-gray-900">Agendar aula</h2>
        <button type="button" on:click={() => { showCreate = false; }} class="text-gray-400 hover:text-gray-600 transition">
          <svg class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12"/>
          </svg>
        </button>
      </div>

      <!-- Body (scrollável) -->
      <div class="flex-1 space-y-4 overflow-y-auto p-6">
        {#if createInfo}
          <p class="rounded-lg bg-green-50 px-3 py-2 text-sm text-green-700">{createInfo}</p>
        {/if}
        {#if createSkipped.length}
          <div class="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">
            <p class="font-medium">Estas datas não foram agendadas:</p>
            <ul class="mt-1 list-disc pl-5">
              {#each createSkipped.slice(0, 8) as item}
                <li>{item}</li>
              {/each}
            </ul>
            {#if createSkipped.length > 8}
              <p class="mt-1">e mais {createSkipped.length - 8}.</p>
            {/if}
            {#if createSkipped.some((i) => i.includes('disponibilidade'))}
              <a href="/app/schedule/availability" class="mt-1 inline-block underline font-semibold">Configurar disponibilidade →</a>
            {/if}
          </div>
        {/if}
        {#if createError}
          <p class="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600">
            {createError}
            {#if createError.includes('disponibilidade')}
              <a href="/app/schedule/availability" class="ml-1 underline font-semibold">Configurar disponibilidade →</a>
            {/if}
          </p>
        {/if}

        <div class="rounded-lg border border-gray-200 p-1">
          <div class="grid grid-cols-2 gap-1">
            <button
              type="button"
              on:click={() => (createMode = 'single')}
              class="rounded-md px-3 py-2 text-xs font-semibold transition {createMode === 'single' ? 'bg-blue-600 text-white' : 'text-gray-600 hover:bg-gray-50'}"
            >
              Aula única
            </button>
            <button
              type="button"
              on:click={() => (createMode = 'recurring')}
              class="rounded-md px-3 py-2 text-xs font-semibold transition {createMode === 'recurring' ? 'bg-blue-600 text-white' : 'text-gray-600 hover:bg-gray-50'}"
            >
              Agenda fixa
            </button>
          </div>
        </div>

        <div>
          <div class="mb-1 flex items-center justify-between">
            <p class="block text-xs font-semibold text-gray-600">
              {additionalStudentIds.length > 0 ? `Alunos no grupo (${additionalStudentIds.length + 1})` : 'Aluno *'}
            </p>
            {#if createForm.student_id}
              <!-- Filtra alunos já selecionados pra evitar duplicata. Só
                   mostra o botão se há aluno restante pra escolher. -->
              {@const availableExtras = students.filter(s =>
                String(s.id) !== createForm.student_id
                && !additionalStudentIds.includes(s.id)
              )}
              {#if availableExtras.length > 0 && additionalStudentIds.length < 11}
                <button type="button"
                  on:click={() => additionalStudentIds = [...additionalStudentIds, availableExtras[0].id]}
                  class="text-xs font-medium text-blue-600 hover:text-blue-800 transition">
                  + Adicionar outro aluno
                </button>
              {/if}
            {/if}
          </div>
          <select bind:value={createForm.student_id} on:change={refreshRecurringEndDate} required
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500">
            <option value="">Selecione...</option>
            {#each students.filter(s => !additionalStudentIds.includes(s.id)) as s}
              <option value={s.id}>{s.full_name}</option>
            {/each}
          </select>

          <!-- Lista de alunos extras (grupo/dupla). Cada um tem seu select
               independente + botão X pra remover. -->
          {#each additionalStudentIds as extraId, idx (idx)}
            <div class="mt-2 flex items-center gap-2">
              <select bind:value={additionalStudentIds[idx]}
                class="flex-1 rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500">
                {#each students.filter(s =>
                  String(s.id) !== createForm.student_id
                  && (s.id === extraId || !additionalStudentIds.includes(s.id))
                ) as s}
                  <option value={s.id}>{s.full_name}</option>
                {/each}
              </select>
              <button type="button"
                on:click={() => additionalStudentIds = additionalStudentIds.filter((_, i) => i !== idx)}
                class="rounded-lg border border-red-200 px-2 py-2 text-xs text-red-600 hover:bg-red-50 transition"
                aria-label="Remover aluno do grupo">
                ✕
              </button>
            </div>
          {/each}

          {#if additionalStudentIds.length > 0}
            <p class="mt-1.5 text-xs text-gray-500">
              📚 Aula em <strong>grupo</strong>: cada aluno terá sua própria
              fatura e lembrete, mas compartilham o mesmo horário.
            </p>
          {/if}
        </div>

        {#if isOwnerOrAdmin}
          <div>
            <p class="mb-1 block text-xs font-semibold text-gray-600">Professor *</p>
            <select bind:value={createForm.teacher_id} required
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500">
              <option value="">Selecione...</option>
              {#each teachers as t}<option value={t.id}>{t.full_name}</option>{/each}
            </select>
          </div>
        {/if}

        <div class="grid grid-cols-2 gap-3">
          <div>
            <p class="mb-1 block text-xs font-semibold text-gray-600">Data início *</p>
            <input type="date" bind:value={createForm.date} required
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
          </div>
          {#if createMode === 'single' || recurringForm.weekdays.length <= 1}
            <div>
              <p class="mb-1 block text-xs font-semibold text-gray-600">Horário *</p>
              <input type="time" bind:value={createForm.time} required
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
            </div>
          {/if}
        </div>

        {#if createMode === 'recurring' && recurringForm.weekdays.length > 1}
          <!-- Horários individuais por dia quando múltiplos dias selecionados -->
          <div class="space-y-2 rounded-lg border border-blue-100 bg-blue-50/30 p-3">
            <p class="text-xs font-semibold text-blue-700">Horário por dia</p>
            {#each recurringForm.weekdays as wd}
              <div class="flex items-center gap-3">
                <span class="w-10 text-xs font-semibold text-gray-600">{WEEKDAY_SHORT[wd]}</span>
                <input
                  type="time"
                  bind:value={weekdayTimeMap[wd]}
                  class="flex-1 rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
                />
              </div>
            {/each}
          </div>
        {/if}

        {#if createMode === 'recurring'}
          <div class="space-y-3 rounded-lg border border-blue-100 bg-blue-50/40 p-3">
            <p class="text-xs font-semibold text-blue-700">Recorrência semanal</p>
            <div>
              <p class="mb-1 block text-xs font-semibold text-gray-600">Dias da semana *</p>
              <div class="grid grid-cols-7 gap-1">
                {#each WEEKDAY_SHORT as day, idx}
                  <button
                    type="button"
                    on:click={() => toggleRecurringWeekday(idx)}
                    class="rounded-md px-1 py-1.5 text-[11px] font-semibold transition {recurringForm.weekdays.includes(idx) ? 'bg-blue-600 text-white' : 'bg-white text-gray-600 hover:bg-blue-100'}"
                  >
                    {day}
                  </button>
                {/each}
              </div>
            </div>

            <div class="grid grid-cols-2 gap-3">
              <div>
                <p class="mb-1 block text-xs font-semibold text-gray-600">Data final</p>
                <input
                  type="date"
                  bind:value={recurringForm.end_date}
                  class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
                />
              </div>
              <div>
                <p class="mb-1 block text-xs font-semibold text-gray-600">Máx. de aulas</p>
                <input
                  type="number"
                  min="1"
                  max="120"
                  bind:value={recurringForm.max_occurrences}
                  placeholder="Ex.: 8"
                  class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
                />
              </div>
            </div>
          </div>
        {/if}

        <div class="grid grid-cols-2 gap-3">
          <div>
            <p class="mb-1 block text-xs font-semibold text-gray-600">Duração</p>
            <select bind:value={createForm.duration_minutes}
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none">
              <option value="30">30 min</option>
              <option value="45">45 min</option>
              <option value="60">60 min</option>
            </select>
          </div>
          <div>
            <p class="mb-1 block text-xs font-semibold text-gray-600">Tipo</p>
            <select bind:value={createForm.lesson_type}
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none">
              {#each Object.entries(LESSON_TYPE_LABELS) as [val, lbl]}<option value={val}>{lbl}</option>{/each}
            </select>
          </div>
        </div>

        {#if createForm.lesson_type === 'online' || createForm.lesson_type === 'conversation'}
          <div>
            <p class="mb-1 block text-xs font-semibold text-gray-600">Link da aula</p>
            <input type="url" bind:value={createForm.online_link} placeholder="https://meet.google.com/..."
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
          </div>
        {/if}
      </div>

      <!-- Footer (fixo) — botões sempre visíveis mesmo em landscape -->
      <div class="flex flex-shrink-0 gap-2 border-t border-gray-100 px-6 py-4">
        <button type="button" on:click={() => { showCreate = false; }}
          class="flex-1 rounded-lg border border-gray-200 px-4 py-2 text-sm text-gray-600 hover:bg-gray-50 transition">Cancelar</button>
        <button type="submit" disabled={createSaving}
          class="flex flex-1 items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60 transition">
          {#if createSaving}<span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>{/if}
          {createMode === 'single' ? 'Agendar' : 'Criar recorrência'}
        </button>
      </div>
    </form>
  </div>
{/if}
