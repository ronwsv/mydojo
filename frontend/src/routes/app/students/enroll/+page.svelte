<script lang="ts">
  import LevelEquivalenceInfo from '$lib/components/shared/LevelEquivalenceInfo.svelte';
  import { goto } from '$app/navigation';
  import { page } from '$app/stores';
  import { onMount, onDestroy } from 'svelte';
  import { createContract, sendContractForSigning } from '$lib/api/contracts';
  import { listModalities, type ContractModalityRead } from '$lib/api/contract-modalities';
  import {
    enrollStudent,
    listStudents,
    getStudent,
    BILLING_TYPE_LABELS,
    CONTRACT_LABELS,
    LANGUAGE_LABELS,
    LEVEL_LABELS,
    type BillingType,
    type ContractType,
    type EnrollRequest,
    type Language,
    type LanguageLevel,
    type StudentList,
  } from '$lib/api/students';
  import { listUsers, type UserRead } from '$lib/api/users';
  import { currentUser } from '$lib/stores/auth';
  import ScheduleForm from '$lib/components/schedule/ScheduleForm.svelte';
  import { LEGAL_DEFAULT_POLICY } from '$lib/util/billing-policy';
  import { isValidCPF, isValidEmail } from '$lib/util/validators';
  import { browser } from '$app/environment';

  // ---------------------------------------------------------------------------
  // Stepper
  // ---------------------------------------------------------------------------

  let step = 1; // 1 | 2 | 3 | 4 | 5
  const STEPS = ['Aluno', 'Matrícula', 'Mensalidades', 'Agenda', 'Contrato'];

  // ---------------------------------------------------------------------------
  // Estado — Etapa 1: Aluno
  // ---------------------------------------------------------------------------

  let isExistingStudent = false;
  let existingStudents: StudentList[] = [];
  let studentSearch = '';
  let selectedStudentId: number | null = null;

  // Novo aluno
  let s_name = '';
  let s_phone = '';
  let s_cpf = '';
  let s_rg = '';
  let s_email = '';
  let s_birth = '';
  let s_language: Language = 'english';
  let s_level: LanguageLevel = 'A1';

  // Responsável financeiro
  let hasResponsible = false;
  let r_name = '';
  let r_cpf = '';
  let r_phone = '';
  let r_email = '';

  // Endereço — aberto por padrão porque agora é obrigatório (Asaas exige).
  let showAddress = true;
  let a_zip = '';
  let a_street = '';
  let a_number = '';
  let a_neighborhood = '';
  let a_complement = '';
  let a_city = '';
  let a_state = '';
  let loadingCep = false;

  // ---------------------------------------------------------------------------
  // Estado — Etapa 2: Matrícula
  // ---------------------------------------------------------------------------

  const todayISO = new Date().toISOString().split('T')[0];
  let m_start = todayISO;
  let m_frequency = 2;
  let m_contract: ContractType = 'monthly';
  let m_monthly_value = '';
  let m_lesson_value = '';
  let m_package_lessons = '';
  let m_billing_day = 5;
  let m_notes = '';

  // ---------------------------------------------------------------------------
  // Estado — Etapa 3: Mensalidades
  // ---------------------------------------------------------------------------

  // Calcula data padrão: próximo mês, mesmo dia do billing_day
  // Reativa: recalcula sempre que m_billing_day mudar (usado para pré-preencher ao entrar na etapa 3)
  function defaultFirstDue(billingDay: number): string {
    const d = new Date();
    d.setMonth(d.getMonth() + 1);
    // Clamp para evitar datas inválidas (ex: dia 31 em meses com 30 dias)
    const maxDay = new Date(d.getFullYear(), d.getMonth() + 1, 0).getDate();
    d.setDate(Math.min(billingDay, maxDay));
    return d.toISOString().split('T')[0];
  }

  let p_first_due = '';
  let p_billing_type: BillingType = 'PIX';
  let p_num_invoices = 1;
  // Política de cobrança — pré-preenchida com padrão legal (CDC art. 52 §1º).
  // Professor pode zerar/alterar livremente. Vazio é enviado como undefined.
  let p_interest      = String(LEGAL_DEFAULT_POLICY.interest_rate);
  let p_fine          = String(LEGAL_DEFAULT_POLICY.fine_rate);
  let p_discount      = String(LEGAL_DEFAULT_POLICY.discount_rate);
  let p_discount_days = String(LEGAL_DEFAULT_POLICY.discount_days);

  // ---------------------------------------------------------------------------
  // Estado geral
  // ---------------------------------------------------------------------------

  let saving = false;
  let errorMsg = '';
  let enrolledStudent: { id: number; name: string } | null = null;
  // Após a etapa 3 ser confirmada, guardamos o aluno criado aqui para usar na
  // etapa 4 (agenda opcional). enrolledStudent só vira não-null no FINAL do
  // fluxo (após agendar ou pular) — aí o painel de sucesso é exibido.
  let pendingStudent: { id: number; name: string } | null = null;
  let scheduleInfo = ''; // mensagem ao concluir etapa 4 com agendamento
  let contractInfo = ''; // mensagem ao concluir etapa 5 com contrato

  // ---------------------------------------------------------------------------
  // Estado — Etapa 5: Contrato (opcional)
  // ---------------------------------------------------------------------------

  let modalities: ContractModalityRead[] = [];
  let c_service_description = 'Inglês';
  let c_modality = '';
  let c_session_duration = 60;
  let c_format_online = true;
  // Por padrão, vigência do contrato começa na mesma data da matrícula (m_start);
  // operador pode editar se contrato foi formalizado em data diferente.
  let c_valid_from = '';
  let c_valid_until = '';
  let c_renewal_alert_days = 30;
  let c_punctuality_discount = '';
  let c_interest_rate = '';
  let c_fine_rate = '';
  let c_cancellation_fee = 30;
  let c_notice_days = 30;
  let c_jurisdiction_city = '';
  let c_notes = '';
  // 'draft' = botão Salvar rascunho; 'send' = Salvar e enviar; '' = idle
  let c_saving_action: '' | 'draft' | 'send' = '';

  // Etapa 4 — agenda opcional
  let teachers: UserRead[] = [];
  $: isOwnerOrAdmin = $currentUser?.role === 'OWNER' || $currentUser?.role === 'ADMIN';

  onMount(async () => {
    const [studentsRes, modalitiesRes] = await Promise.all([
      listStudents({ limit: 200 }),
      listModalities().catch(() => [] as ContractModalityRead[]),
    ]);
    existingStudents = studentsRes.items;
    modalities = modalitiesRes.filter((m) => m.is_active);
    if (modalities.length > 0) c_modality = modalities[0].label;
    p_first_due = defaultFirstDue(m_billing_day);

    // Pré-seleção via querystring (?student_id=N) — usado pelo botão "Ativar"
    // na lista de alunos inativos. Joga direto pro modo "Aluno já cadastrado".
    // Se o aluno NÃO estiver nos primeiros 200 (limite de listStudents), busca
    // direto via getStudent para evitar duplicata por silenciosamente cair em
    // "Novo aluno".
    const preselectId = $page.url.searchParams.get('student_id');
    if (preselectId && /^\d+$/.test(preselectId)) {
      const id = Number(preselectId);
      let target: StudentList | undefined = existingStudents.find((s) => s.id === id);
      if (!target) {
        try {
          const fetched = await getStudent(id);
          target = fetched;
          // Injeta no array para que o $: selectedStudent o encontre.
          existingStudents = [fetched, ...existingStudents];
        } catch {
          // ID inválido / outro tenant: ignora e segue com "Novo aluno".
        }
      }
      if (target) {
        isExistingStudent = true;
        selectedStudentId = target.id;
        studentSearch = target.full_name;
      }
    }

    // Detecta rascunho salvo. Mostra banner se houver algo digitado de verdade
    // (nome ou telefone) e o professor não está editando aluno existente.
    // Preselect por ?student_id ganha do banner (foco do operador é o aluno).
    if (browser && !isExistingStudent) {
      try {
        const raw = localStorage.getItem(DRAFT_KEY);
        if (raw) {
          const d = JSON.parse(raw);
          const name = (d.s_name ?? '').trim();
          const phone = (d.s_phone ?? '').trim();
          if (name || phone) {
            hasDraft = true;
            const stepLabel = ['Aluno', 'Matrícula', 'Mensalidades'][((d.step ?? 1) - 1)] ?? 'Aluno';
            draftSummary = name
              ? `${name} (passo ${d.step ?? 1} — ${stepLabel})`
              : `passo ${d.step ?? 1} — ${stepLabel}`;
          }
        }
      } catch {
        // Draft corrompido — ignora silenciosamente.
      }
    }

    // beforeunload: avisa o operador se ele tenta fechar a aba enquanto um POST
    // de contrato está em andamento — race entre createContract e send/Asaas.
    if (typeof window !== 'undefined') {
      window.addEventListener('beforeunload', handleBeforeUnload);
    }
  });

  onDestroy(() => {
    if (typeof window !== 'undefined') {
      window.removeEventListener('beforeunload', handleBeforeUnload);
    }
  });

  function handleBeforeUnload(e: BeforeUnloadEvent) {
    if (c_saving_action) {
      e.preventDefault();
      // Texto custom é ignorado em browsers modernos, mas preventDefault dispara o aviso nativo.
      e.returnValue = '';
    }
  }

  // ---------------------------------------------------------------------------
  // Busca de CEP (ViaCEP — grátis, sem chave)
  // ---------------------------------------------------------------------------

  async function fetchCep() {
    const zip = a_zip.replace(/\D/g, '');
    if (zip.length !== 8) return;
    loadingCep = true;
    try {
      const res = await fetch(`https://viacep.com.br/ws/${zip}/json/`);
      if (!res.ok) return;
      const data = await res.json();
      if (data.erro) return;
      a_street = data.logradouro ?? '';
      a_neighborhood = data.bairro ?? '';
      a_city = data.localidade ?? '';
      a_state = data.uf ?? '';
    } catch {
      // falha silenciosa — campos ficam em branco
    } finally {
      loadingCep = false;
    }
  }

  // ---------------------------------------------------------------------------
  // Filtro de alunos existentes
  // ---------------------------------------------------------------------------

  $: filteredStudents = studentSearch.trim()
    ? existingStudents.filter(s =>
        s.full_name.toLowerCase().includes(studentSearch.toLowerCase()) ||
        (s.email ?? '').toLowerCase().includes(studentSearch.toLowerCase()) ||
        (s.phone ?? '').includes(studentSearch)
      )
    : existingStudents;

  $: selectedStudent = existingStudents.find(s => s.id === selectedStudentId) ?? null;

  // ---------------------------------------------------------------------------
  // Validação por etapa
  // ---------------------------------------------------------------------------

  // Para novo aluno, exigimos os dados necessários pra Asaas (CPF + endereço)
  // e DocuSeal (e-mail). Sem isso, professor descobre os faltantes só no passo 5
  // ou na hora de emitir boleto. Aluno já cadastrado pula tudo.
  $: step1Valid = isExistingStudent
    ? selectedStudentId !== null
    : s_name.trim().length >= 2
      && s_phone.trim().length >= 8
      && isValidCPF(s_cpf)
      && isValidEmail(s_email)
      && a_zip.replace(/\D/g, '').length === 8
      && a_street.trim().length > 0
      && a_number.trim().length > 0
      && a_neighborhood.trim().length > 0
      && a_city.trim().length > 0
      && a_state.length === 2;

  $: step2Valid = m_start !== '' && m_frequency >= 1 && (
    m_contract === 'monthly' ? parseFloat(m_monthly_value) > 0 :
    m_contract === 'package' ? parseFloat(m_lesson_value) > 0 && parseInt(m_package_lessons) > 0 :
    parseFloat(m_lesson_value) > 0
  );

  $: step3Valid = p_first_due !== '' && p_num_invoices >= 1;

  // ---------------------------------------------------------------------------
  // Rascunho persistente — localStorage
  // ---------------------------------------------------------------------------
  // Wizard tem ~30 campos. Se o professor fechar a aba no meio, perde tudo.
  // Salvamos snapshot a cada mudança (reativo Svelte) e oferecemos restaurar
  // ao reabrir. Limpamos após sucesso (enrolledStudent != null) ou "Descartar".
  // Versionamos a chave pra invalidar drafts antigos se mudarmos o shape.

  const DRAFT_KEY = 'enroll-wizard-draft-v1';
  let draftRestored = false;
  let hasDraft = false;
  let draftSummary = '';

  function getDraft() {
    return {
      step,
      s_name, s_phone, s_cpf, s_rg, s_email, s_birth, s_language, s_level,
      hasResponsible, r_name, r_cpf, r_phone, r_email,
      showAddress, a_zip, a_street, a_number, a_neighborhood, a_complement, a_city, a_state,
      m_start, m_frequency, m_contract, m_monthly_value, m_lesson_value,
      m_package_lessons, m_billing_day, m_notes,
      p_first_due, p_billing_type, p_num_invoices,
      p_interest, p_fine, p_discount, p_discount_days,
      c_service_description, c_modality, c_session_duration, c_format_online,
      c_valid_from, c_valid_until, c_renewal_alert_days,
      c_punctuality_discount, c_interest_rate, c_fine_rate,
      c_cancellation_fee, c_notice_days, c_jurisdiction_city, c_notes,
    };
  }

  function restoreDraft() {
    if (!browser) return;
    const raw = localStorage.getItem(DRAFT_KEY);
    if (!raw) return;
    try {
      const d = JSON.parse(raw);
      // Aplica só campos que existem no draft (defensivo contra shape antigo).
      if (typeof d.step === 'number') step = d.step;
      s_name = d.s_name ?? '';
      s_phone = d.s_phone ?? '';
      s_cpf = d.s_cpf ?? '';
      s_rg = d.s_rg ?? '';
      s_email = d.s_email ?? '';
      s_birth = d.s_birth ?? '';
      if (d.s_language) s_language = d.s_language;
      if (d.s_level) s_level = d.s_level;
      hasResponsible = !!d.hasResponsible;
      r_name = d.r_name ?? '';
      r_cpf = d.r_cpf ?? '';
      r_phone = d.r_phone ?? '';
      r_email = d.r_email ?? '';
      if (typeof d.showAddress === 'boolean') showAddress = d.showAddress;
      a_zip = d.a_zip ?? '';
      a_street = d.a_street ?? '';
      a_number = d.a_number ?? '';
      a_neighborhood = d.a_neighborhood ?? '';
      a_complement = d.a_complement ?? '';
      a_city = d.a_city ?? '';
      a_state = d.a_state ?? '';
      if (d.m_start) m_start = d.m_start;
      if (typeof d.m_frequency === 'number') m_frequency = d.m_frequency;
      if (d.m_contract) m_contract = d.m_contract;
      m_monthly_value = d.m_monthly_value ?? '';
      m_lesson_value = d.m_lesson_value ?? '';
      m_package_lessons = d.m_package_lessons ?? '';
      if (typeof d.m_billing_day === 'number') m_billing_day = d.m_billing_day;
      m_notes = d.m_notes ?? '';
      p_first_due = d.p_first_due ?? '';
      if (d.p_billing_type) p_billing_type = d.p_billing_type;
      if (typeof d.p_num_invoices === 'number') p_num_invoices = d.p_num_invoices;
      p_interest = d.p_interest ?? p_interest;
      p_fine = d.p_fine ?? p_fine;
      p_discount = d.p_discount ?? p_discount;
      p_discount_days = d.p_discount_days ?? p_discount_days;
      c_service_description = d.c_service_description ?? c_service_description;
      c_modality = d.c_modality ?? c_modality;
      if (typeof d.c_session_duration === 'number') c_session_duration = d.c_session_duration;
      if (typeof d.c_format_online === 'boolean') c_format_online = d.c_format_online;
      c_valid_from = d.c_valid_from ?? '';
      c_valid_until = d.c_valid_until ?? '';
      if (typeof d.c_renewal_alert_days === 'number') c_renewal_alert_days = d.c_renewal_alert_days;
      c_punctuality_discount = d.c_punctuality_discount ?? '';
      c_interest_rate = d.c_interest_rate ?? '';
      c_fine_rate = d.c_fine_rate ?? '';
      if (typeof d.c_cancellation_fee === 'number') c_cancellation_fee = d.c_cancellation_fee;
      if (typeof d.c_notice_days === 'number') c_notice_days = d.c_notice_days;
      c_jurisdiction_city = d.c_jurisdiction_city ?? '';
      c_notes = d.c_notes ?? '';
    } catch {
      // Draft corrompido — ignora e limpa.
      localStorage.removeItem(DRAFT_KEY);
    }
    draftRestored = true;
    hasDraft = false;
  }

  function discardDraft() {
    if (browser) localStorage.removeItem(DRAFT_KEY);
    draftRestored = true;
    hasDraft = false;
  }

  // Auto-save: dispara em qualquer mudança dos campos persistidos. Só roda
  // depois que o componente sobe (browser) e enquanto não há aluno matriculado.
  // Tem que ler todos os campos para reagir — readState força o tracking.
  $: if (browser && !pendingStudent && !enrolledStudent) {
    // eslint-disable-next-line @typescript-eslint/no-unused-vars
    const readState = [
      step, s_name, s_phone, s_cpf, s_email, s_birth, s_language, s_level,
      hasResponsible, r_name, r_cpf, r_phone, r_email,
      showAddress, a_zip, a_street, a_number, a_neighborhood, a_complement, a_city, a_state,
      m_start, m_frequency, m_contract, m_monthly_value, m_lesson_value,
      m_package_lessons, m_billing_day, m_notes,
      p_first_due, p_billing_type, p_num_invoices,
      p_interest, p_fine, p_discount, p_discount_days,
      c_service_description, c_modality, c_session_duration, c_format_online,
      c_valid_from, c_valid_until, c_renewal_alert_days,
      c_punctuality_discount, c_interest_rate, c_fine_rate,
      c_cancellation_fee, c_notice_days, c_jurisdiction_city, c_notes,
    ];
    try { localStorage.setItem(DRAFT_KEY, JSON.stringify(getDraft())); } catch {}
  }

  // ---------------------------------------------------------------------------
  // Resumo para confirmação
  // ---------------------------------------------------------------------------

  // Para alunos existentes, usa os dados do aluno selecionado; para novos, usa o formulário
  $: displayLanguage = isExistingStudent
    ? (selectedStudent ? LANGUAGE_LABELS[selectedStudent.language as Language] : '—')
    : LANGUAGE_LABELS[s_language];

  $: displayLevel = isExistingStudent
    ? (selectedStudent?.level ?? '—')
    : s_level;

  // Valor da fatura: package = total (lesson_value × package_lessons)
  $: invoiceAmount = m_contract === 'monthly'
    ? parseFloat(m_monthly_value || '0')
    : m_contract === 'package'
      ? parseFloat(m_lesson_value || '0') * parseInt(m_package_lessons || '0')
      : parseFloat(m_lesson_value || '0');

  // Mês de referência da 1ª fatura (mês das aulas que ela cobre).
  // T12:00:00 evita o bug de timezone — sem isso `new Date('2026-07-20')`
  // é parseado como UTC e em SP mostra 19/jul.
  $: referenceMonth = p_first_due
    ? new Date(p_first_due + 'T12:00:00').toLocaleDateString('pt-BR', { month: 'long', year: 'numeric' })
    : '—';

  $: summary = {
    aluno: isExistingStudent ? selectedStudent?.full_name : s_name,
    idioma: displayLanguage,
    nivel: displayLevel,
    contrato: CONTRACT_LABELS[m_contract],
    valor: invoiceAmount,
    frequencia: m_frequency,
    inicio: m_start,
    primerVencimento: p_first_due,
    formaPagamento: BILLING_TYPE_LABELS[p_billing_type],
    numFaturas: p_num_invoices,
    referenceMonth,
    responsavel: hasResponsible ? r_name : (isExistingStudent ? selectedStudent?.full_name : s_name),
  };

  // ---------------------------------------------------------------------------
  // Submissão
  // ---------------------------------------------------------------------------

  async function submit() {
    saving = true;
    errorMsg = '';
    try {
      const req: EnrollRequest = {
        // Etapa 1
        student_id: isExistingStudent ? (selectedStudentId ?? undefined) : undefined,
        full_name: isExistingStudent ? undefined : s_name.trim(),
        email: isExistingStudent ? undefined : (s_email.trim() || undefined),
        phone: isExistingStudent ? undefined : (s_phone.trim() || undefined),
        cpf: isExistingStudent ? undefined : (s_cpf.replace(/\D/g, '') || undefined),
        rg: isExistingStudent ? undefined : (s_rg.trim() || undefined),
        birth_date: isExistingStudent ? undefined : (s_birth || undefined),
        language: s_language,
        level: s_level,
        // Endereço
        address_zip: a_zip.replace(/\D/g, '') || undefined,
        address_street: a_street.trim() || undefined,
        address_number: a_number.trim() || undefined,
        address_neighborhood: a_neighborhood.trim() || undefined,
        address_complement: a_complement.trim() || undefined,
        address_city: a_city.trim() || undefined,
        address_state: a_state.trim() || undefined,
        // Responsável
        responsible_name: hasResponsible ? r_name.trim() || undefined : undefined,
        responsible_cpf: hasResponsible ? r_cpf.replace(/\D/g, '') || undefined : undefined,
        responsible_phone: hasResponsible ? r_phone.trim() || undefined : undefined,
        responsible_email: hasResponsible ? r_email.trim() || undefined : undefined,

        // Etapa 2
        start_date: m_start,
        weekly_frequency: m_frequency,
        contract_type: m_contract,
        monthly_value: m_contract === 'monthly' ? parseFloat(m_monthly_value) : undefined,
        lesson_value: m_contract !== 'monthly' ? parseFloat(m_lesson_value) : undefined,
        package_lessons: m_contract === 'package' ? parseInt(m_package_lessons) : undefined,
        billing_day: m_billing_day,
        pedagogical_notes: m_notes.trim() || undefined,

        // Etapa 3
        first_due_date: p_first_due,
        billing_type: p_billing_type,
        num_invoices: p_num_invoices,
        default_interest_rate: p_interest ? parseFloat(p_interest) : undefined,
        default_fine_rate: p_fine ? parseFloat(p_fine) : undefined,
        default_discount_rate: p_discount ? parseFloat(p_discount) : undefined,
        default_discount_days: p_discount_days ? parseInt(p_discount_days) : undefined,
      };

      const result = await enrollStudent(req);

      // Após a matrícula salvar, o aluno fica "pendente" — o fluxo continua nas
      // etapas opcionais 4 (Agenda) e 5 (Contrato). O painel de sucesso só
      // aparece quando o operador concluir/pular ambas.
      pendingStudent = { id: result.student.id, name: result.student.full_name };
      // Submit bem-sucedido — descarta rascunho. O reativo de save já parou de
      // gravar (guard de pendingStudent), mas removeItem deixa explícito.
      if (browser) localStorage.removeItem(DRAFT_KEY);
      // Pré-carrega lista de professores para o select da etapa 4 (sem await — não bloqueia o avanço).
      if (isOwnerOrAdmin) {
        listUsers({ limit: 50 })
          .then((u) => { teachers = u.filter((x) => x.role === 'OWNER' || x.role === 'ADMIN' || x.role === 'TEACHER'); })
          .catch(() => { teachers = []; });
      }
      saving = false;
      step = 4;
      return;
    } catch (e: any) {
      errorMsg = e?.message ?? 'Erro ao realizar a matrícula.';
      saving = false;
    }
  }

  function fmtBrl(v: number) {
    return new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(v);
  }

  // Etapa 4 — agenda opcional: avança para o passo 5 (Contrato), também opcional.
  // Pré-preenche a vigência do contrato com a data de início da matrícula —
  // operador pode editar se o contrato for formalizado em data diferente.
  function goToContractStep() {
    if (!c_valid_from) c_valid_from = m_start;
  }

  function skipScheduling() {
    if (!pendingStudent) return;
    goToContractStep();
    step = 5;
  }

  function onScheduleSuccess(info: { type: 'single' | 'recurring'; count: number }) {
    if (!pendingStudent) return;
    scheduleInfo = info.type === 'single'
      ? 'Primeira aula agendada com sucesso.'
      : `Agenda fixa criada: ${info.count} aula(s).`;
    goToContractStep();
    step = 5;
  }

  // ---------------------------------------------------------------------------
  // Etapa 5 — Contrato (opcional)
  // ---------------------------------------------------------------------------

  function finishWithoutContract() {
    if (!pendingStudent) return;
    enrolledStudent = pendingStudent;
    pendingStudent = null;
  }

  async function saveContract(action: 'draft' | 'send') {
    if (!pendingStudent) return;
    if (!c_modality) { errorMsg = 'Selecione a modalidade.'; return; }
    c_saving_action = action;
    errorMsg = '';
    try {
      const contract = await createContract({
        student_id: pendingStudent.id,
        service_description: c_service_description.trim() || 'Inglês',
        modality: c_modality,
        session_duration_minutes: c_session_duration,
        format_online: c_format_online,
        valid_from: c_valid_from || m_start,
        valid_until: c_valid_until || null,
        punctuality_discount_percent: c_punctuality_discount ? Number(c_punctuality_discount) : null,
        interest_rate: c_interest_rate ? Number(c_interest_rate) : null,
        fine_rate: c_fine_rate ? Number(c_fine_rate) : null,
        cancellation_fee_percent: c_cancellation_fee,
        notice_days: c_notice_days,
        renewal_alert_days: c_renewal_alert_days,
        jurisdiction_city: c_jurisdiction_city.trim() || null,
        notes: c_notes.trim() || null,
      });

      if (action === 'send') {
        try {
          await sendContractForSigning(contract.id);
          contractInfo = 'Contrato criado e enviado para assinatura.';
        } catch (e: any) {
          // Contrato JÁ foi criado em DRAFT — o problema é só no envio.
          contractInfo = `Contrato criado em rascunho. Falha ao enviar para assinatura: ${e?.message ?? 'erro desconhecido'}.`;
        }
      } else {
        contractInfo = 'Contrato criado em rascunho.';
      }

      enrolledStudent = pendingStudent;
      pendingStudent = null;
    } catch (e: any) {
      errorMsg = e?.message ?? 'Erro ao criar contrato.';
    } finally {
      c_saving_action = '';
    }
  }
</script>

<svelte:head>
  <title>Nova Matrícula — Bazarof</title>
</svelte:head>

<div class="mx-auto max-w-2xl space-y-6">

  <!-- ====================================================================== -->
  <!-- Cabeçalho                                                               -->
  <!-- ====================================================================== -->
  <div class="flex items-center justify-between">
    <div>
      <h1 class="text-2xl font-bold text-gray-900">Nova Matrícula</h1>
      <p class="mt-0.5 text-sm text-gray-500">Cadastre um aluno e gere as mensalidades</p>
    </div>
    <a href="/app/students" class="text-sm text-gray-400 hover:text-gray-600">← Voltar</a>
  </div>

  <!-- ====================================================================== -->
  <!-- Stepper                                                                 -->
  <!-- ====================================================================== -->
  {#if !enrolledStudent}
  <div class="flex items-center gap-0">
    {#each STEPS as label, i}
      {@const n = i + 1}
      {@const active = step === n}
      {@const done = step > n}
      <div class="flex flex-1 items-center">
        <!-- Círculo -->
        <div class="flex flex-col items-center">
          <div class="flex h-8 w-8 items-center justify-center rounded-full border-2 text-sm font-bold transition-colors
            {done ? 'border-blue-500 bg-blue-500 text-white' : active ? 'border-blue-500 bg-white text-blue-600' : 'border-gray-200 bg-white text-gray-400'}">
            {#if done}
              <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7" />
              </svg>
            {:else}
              {n}
            {/if}
          </div>
          <span class="mt-1 text-xs font-medium {active ? 'text-blue-600' : done ? 'text-blue-500' : 'text-gray-400'}">{label}</span>
        </div>
        <!-- Linha conectora -->
        {#if n < STEPS.length}
          <div class="flex-1 mx-2 h-0.5 mt-[-12px] {done ? 'bg-blue-400' : 'bg-gray-200'}"></div>
        {/if}
      </div>
    {/each}
  </div>
  {/if}

  <!-- ====================================================================== -->
  <!-- Painel de sucesso — exibido após a matrícula ser concluída             -->
  <!-- ====================================================================== -->
  {#if enrolledStudent}
    <div class="rounded-xl border border-emerald-200 bg-emerald-50 p-6 ring-1 ring-emerald-100">
      <div class="flex items-center gap-3 mb-4">
        <div class="flex h-10 w-10 items-center justify-center rounded-full bg-emerald-500">
          <svg class="h-5 w-5 text-white" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7" />
          </svg>
        </div>
        <div>
          <h2 class="text-base font-semibold text-emerald-800">Matrícula realizada!</h2>
          <p class="text-sm text-emerald-600">{enrolledStudent.name} cadastrado e mensalidades geradas.</p>
        </div>
      </div>
      {#if errorMsg}
        <div class="mb-3 rounded-lg bg-amber-50 px-4 py-3 text-sm text-amber-700 ring-1 ring-amber-200">{errorMsg}</div>
      {/if}
      {#if scheduleInfo}
        <div class="mb-3 rounded-lg bg-white px-4 py-3 text-sm text-emerald-700 ring-1 ring-emerald-200">{scheduleInfo}</div>
      {/if}
      {#if contractInfo}
        {@const isContractFailure = contractInfo.toLowerCase().includes('falha')}
        <div class="mb-3 rounded-lg px-4 py-3 text-sm ring-1
          {isContractFailure ? 'bg-amber-50 text-amber-800 ring-amber-200' : 'bg-white text-emerald-700 ring-emerald-200'}">
          {#if isContractFailure}<span class="mr-1">⚠</span>{/if}{contractInfo}
        </div>
      {/if}
      <p class="mb-4 text-sm font-medium text-gray-700">O que deseja fazer agora?</p>
      <div class="flex flex-col gap-2">
        {#if !contractInfo}
          <!-- Atalho de rede de segurança: só aparece quando o operador pulou o passo 5
               sem criar contrato (contractInfo vazio). Se contrato já foi criado/enviado
               não faz sentido exibir esse CTA. -->
          <a
            href="/app/contracts/new?student_id={enrolledStudent.id}"
            class="flex items-center justify-between rounded-lg bg-white px-4 py-3 text-sm font-semibold text-gray-800 ring-1 ring-gray-200 transition hover:bg-gray-50 hover:ring-blue-300"
          >
            <span>Criar contrato para este aluno</span>
            <span class="text-gray-400">→</span>
          </a>
        {/if}
        <a
          href="/app/schedule"
          class="flex items-center justify-between rounded-lg bg-white px-4 py-3 text-sm font-semibold text-gray-800 ring-1 ring-gray-200 transition hover:bg-gray-50 hover:ring-blue-300"
        >
          <span>Agendar primeira aula</span>
          <span class="text-gray-400">→</span>
        </a>
        <a
          href="/app/students"
          class="px-4 py-2 text-center text-sm text-gray-400 hover:text-gray-600 transition"
        >
          Voltar para lista de alunos
        </a>
      </div>
    </div>
  {/if}

  <!-- Banner de rascunho salvo (localStorage). Aparece só quando há rascunho
       de verdade (nome ou telefone) e o professor ainda não decidiu. -->
  {#if hasDraft && !draftRestored && !enrolledStudent}
    <div class="rounded-lg border border-blue-200 bg-blue-50 p-3 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
      <p class="text-sm text-blue-800">
        📝 Há um rascunho de matrícula salvo — <strong>{draftSummary}</strong>.
      </p>
      <div class="flex gap-2">
        <button type="button" on:click={discardDraft}
          class="rounded-lg border border-blue-200 bg-white px-3 py-1.5 text-xs font-medium text-blue-700 hover:bg-blue-100 transition">
          Descartar
        </button>
        <button type="button" on:click={restoreDraft}
          class="rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-700 transition">
          Continuar de onde parei
        </button>
      </div>
    </div>
  {/if}

  <!-- ====================================================================== -->
  <!-- Etapa 1 — Aluno                                                         -->
  <!-- ====================================================================== -->
  {#if !enrolledStudent && step === 1}
    <div class="rounded-xl bg-white p-6 ring-1 ring-gray-100 space-y-5">
      <h2 class="text-xs font-semibold uppercase tracking-wider text-gray-500 border-b border-gray-100 pb-3">Aluno</h2>

      <!-- Toggle: existente ou novo -->
      <div class="flex gap-4">
        <label class="flex cursor-pointer items-center gap-2">
          <input type="radio" bind:group={isExistingStudent} value={false}
            class="h-4 w-4 border-gray-300 text-blue-600" />
          <span class="text-sm font-medium text-gray-700">Novo aluno</span>
        </label>
        <label class="flex cursor-pointer items-center gap-2">
          <input type="radio" bind:group={isExistingStudent} value={true}
            class="h-4 w-4 border-gray-300 text-blue-600" />
          <span class="text-sm font-medium text-gray-700">Aluno já cadastrado</span>
        </label>
      </div>

      {#if isExistingStudent}
        <!-- Busca de aluno existente -->
        <div>
          <label class="block text-sm font-medium text-gray-700 mb-1">Buscar aluno</label>
          <input
            type="text"
            bind:value={studentSearch}
            placeholder="Nome, e-mail ou telefone…"
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100"
          />
          {#if filteredStudents.length > 0}
            <div class="mt-1 max-h-48 overflow-y-auto rounded-lg border border-gray-200 bg-white shadow-sm">
              {#each filteredStudents.slice(0, 20) as s}
                <button
                  type="button"
                  on:click={() => { selectedStudentId = s.id; studentSearch = s.full_name; }}
                  class="w-full text-left px-3 py-2 text-sm hover:bg-blue-50 transition-colors
                    {selectedStudentId === s.id ? 'bg-blue-50 font-semibold text-blue-700' : 'text-gray-700'}"
                >
                  <span class="font-medium">{s.full_name}</span>
                  {#if s.email}<span class="ml-2 text-xs text-gray-400">{s.email}</span>{/if}
                </button>
              {/each}
            </div>
          {/if}
          {#if selectedStudent}
            <p class="mt-2 text-xs text-emerald-600">
              ✓ {selectedStudent.full_name} selecionado
            </p>
          {/if}
        </div>

      {:else}
        <!-- Formulário de novo aluno -->
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div class="sm:col-span-2">
            <label class="block text-sm font-medium text-gray-700 mb-1">Nome completo *</label>
            <input type="text" bind:value={s_name} placeholder="Ex: Maria da Silva"
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
          </div>

          <div>
            <label class="block text-sm font-medium text-gray-700 mb-1">Telefone / WhatsApp *</label>
            <input type="tel" bind:value={s_phone} placeholder="(11) 99999-9999"
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
          </div>

          <div>
            <label class="block text-sm font-medium text-gray-700 mb-1">CPF *</label>
            <input type="text" bind:value={s_cpf} placeholder="000.000.000-00"
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
            {#if s_cpf && !isValidCPF(s_cpf)}
              <p class="mt-1 text-xs text-red-600">CPF inválido — verifique os dígitos.</p>
            {/if}
          </div>

          <div>
            <label class="block text-sm font-medium text-gray-700 mb-1">RG</label>
            <input type="text" bind:value={s_rg} placeholder="00.000.000-0"
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
          </div>

          <div>
            <label class="block text-sm font-medium text-gray-700 mb-1">E-mail *</label>
            <input type="email" bind:value={s_email} placeholder="aluno@email.com"
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
            {#if s_email && !isValidEmail(s_email)}
              <p class="mt-1 text-xs text-red-600">E-mail inválido.</p>
            {/if}
          </div>

          <div>
            <label class="block text-sm font-medium text-gray-700 mb-1">Data de nascimento</label>
            <input type="date" bind:value={s_birth}
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
          </div>

          <div>
            <label class="block text-sm font-medium text-gray-700 mb-1">Idioma</label>
            <select bind:value={s_language}
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100">
              {#each Object.entries(LANGUAGE_LABELS) as [val, label]}
                <option value={val}>{label}</option>
              {/each}
            </select>
          </div>

          <div>
            <div class="mb-1 flex items-center justify-between gap-2">
              <label class="block text-sm font-medium text-gray-700">Nível (CEFR)</label>
              <LevelEquivalenceInfo />
            </div>
            <select bind:value={s_level}
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100">
              {#each Object.entries(LEVEL_LABELS) as [val, label]}
                <option value={val}>{label}</option>
              {/each}
            </select>
          </div>
        </div>

        <!-- Responsável financeiro -->
        <div>
          <label class="flex cursor-pointer items-center gap-2">
            <input type="checkbox" bind:checked={hasResponsible}
              class="h-4 w-4 rounded border-gray-300 text-blue-600" />
            <span class="text-sm font-medium text-gray-700">O aluno é menor de idade ou outra pessoa é responsável pelo pagamento</span>
          </label>

          {#if hasResponsible}
            <div class="mt-3 grid grid-cols-1 sm:grid-cols-2 gap-4 rounded-lg bg-gray-50 p-4 ring-1 ring-gray-100">
              <p class="sm:col-span-2 text-xs font-semibold uppercase tracking-wider text-gray-500">Responsável financeiro</p>
              <div class="sm:col-span-2">
                <label class="block text-sm font-medium text-gray-700 mb-1">Nome *</label>
                <input type="text" bind:value={r_name} placeholder="Nome do responsável"
                  class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
              </div>
              <div>
                <label class="block text-sm font-medium text-gray-700 mb-1">CPF / CNPJ</label>
                <input type="text" bind:value={r_cpf} placeholder="000.000.000-00"
                  class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
              </div>
              <div>
                <label class="block text-sm font-medium text-gray-700 mb-1">Telefone</label>
                <input type="tel" bind:value={r_phone} placeholder="(11) 99999-9999"
                  class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
              </div>
              <div class="col-span-2">
                <label class="block text-sm font-medium text-gray-700 mb-1">E-mail (recebe boletos)</label>
                <input type="email" bind:value={r_email} placeholder="responsavel@email.com"
                  class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
              </div>
            </div>
          {/if}
        </div>

        <!-- Endereço (opcional) -->
        <div>
          <button type="button" on:click={() => showAddress = !showAddress}
            class="flex items-center gap-2 text-sm font-medium text-gray-500 hover:text-gray-700">
            <span class="flex h-5 w-5 items-center justify-center rounded border border-gray-200 text-xs">
              {showAddress ? '−' : '+'}
            </span>
            Endereço * {showAddress ? '(ocultar)' : '(necessário para boleto)'}
          </button>

          {#if showAddress}
            <div class="mt-3 grid grid-cols-1 sm:grid-cols-4 gap-3 rounded-lg bg-gray-50 p-4 ring-1 ring-gray-100">
              <div class="sm:col-span-1">
                <label class="block text-sm font-medium text-gray-700 mb-1">CEP *</label>
                <input type="text" bind:value={a_zip} on:blur={fetchCep} placeholder="00000-000"
                  class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
                {#if loadingCep}
                  <p class="mt-1 text-xs text-blue-500">Buscando…</p>
                {/if}
              </div>
              <div class="sm:col-span-3">
                <label class="block text-sm font-medium text-gray-700 mb-1">Rua / Logradouro *</label>
                <input type="text" bind:value={a_street} placeholder="Rua das Flores"
                  class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
              </div>
              <div>
                <label class="block text-sm font-medium text-gray-700 mb-1">Número *</label>
                <input type="text" bind:value={a_number} placeholder="123"
                  class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
              </div>
              <div class="sm:col-span-2">
                <label class="block text-sm font-medium text-gray-700 mb-1">Bairro *</label>
                <input type="text" bind:value={a_neighborhood}
                  class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
              </div>
              <div>
                <label class="block text-sm font-medium text-gray-700 mb-1">Complemento</label>
                <input type="text" bind:value={a_complement} placeholder="Apto 4B"
                  class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
              </div>
              <div class="sm:col-span-3">
                <label class="block text-sm font-medium text-gray-700 mb-1">Cidade *</label>
                <input type="text" bind:value={a_city}
                  class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
              </div>
              <div>
                <label class="block text-sm font-medium text-gray-700 mb-1">UF *</label>
                <select bind:value={a_state}
                  class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100">
                  <option value="">—</option>
                  {#each ['AC','AL','AM','AP','BA','CE','DF','ES','GO','MA','MG','MS','MT','PA','PB','PE','PI','PR','RJ','RN','RO','RR','RS','SC','SE','SP','TO'] as uf}
                    <option value={uf}>{uf}</option>
                  {/each}
                </select>
              </div>
            </div>
          {/if}
        </div>
      {/if}
    </div>

    <div class="flex justify-end">
      <button
        type="button"
        disabled={!step1Valid}
        on:click={() => step = 2}
        class="rounded-lg bg-blue-600 px-6 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-blue-700 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
      >
        Próximo →
      </button>
    </div>
  {/if}

  <!-- ====================================================================== -->
  <!-- Etapa 2 — Matrícula                                                      -->
  <!-- ====================================================================== -->
  {#if !enrolledStudent && step === 2}
    <div class="rounded-xl bg-white p-6 ring-1 ring-gray-100 space-y-5">
      <h2 class="text-xs font-semibold uppercase tracking-wider text-gray-500 border-b border-gray-100 pb-3">Informações da Matrícula</h2>

      <div class="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div>
          <label class="block text-sm font-medium text-gray-700 mb-1">Data de início *</label>
          <input type="date" bind:value={m_start}
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
        </div>

        <div>
          <label class="block text-sm font-medium text-gray-700 mb-1">Freq. semanal *</label>
          <select bind:value={m_frequency}
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100">
            {#each [1,2,3,4,5] as f}
              <option value={f}>{f}× por semana</option>
            {/each}
          </select>
        </div>

        <div>
          <label class="block text-sm font-medium text-gray-700 mb-1">Tipo de contrato *</label>
          <select bind:value={m_contract}
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100">
            <option value="monthly">Mensalidade fixa</option>
            <option value="package">Pacote de aulas</option>
            <option value="single">Aula avulsa</option>
          </select>
        </div>
      </div>

      <!-- Campos condicionais ao tipo de contrato -->
      {#if m_contract === 'monthly'}
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-1">Valor da mensalidade (R$) *</label>
            <input type="number" bind:value={m_monthly_value} min="0" step="0.01" placeholder="0,00"
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
          </div>
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-1">Dia de vencimento</label>
            <select bind:value={m_billing_day}
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100">
              {#each Array.from({length: 28}, (_, i) => i + 1) as d}
                <option value={d}>Dia {d}</option>
              {/each}
            </select>
          </div>
        </div>

      {:else if m_contract === 'package'}
        <div class="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-1">Valor por aula (R$) *</label>
            <input type="number" bind:value={m_lesson_value} min="0" step="0.01" placeholder="0,00"
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
          </div>
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-1">Aulas no pacote *</label>
            <input type="number" bind:value={m_package_lessons} min="1" placeholder="8"
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
          </div>
          <div class="flex items-end pb-2">
            {#if parseFloat(m_lesson_value) > 0 && parseInt(m_package_lessons) > 0}
              <span class="text-sm font-semibold text-gray-700">
                Total: {fmtBrl(parseFloat(m_lesson_value) * parseInt(m_package_lessons))}
              </span>
            {/if}
          </div>
        </div>

      {:else}
        <div>
          <label class="block text-sm font-medium text-gray-700 mb-1">Valor da aula (R$) *</label>
          <input type="number" bind:value={m_lesson_value} min="0" step="0.01" placeholder="0,00"
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
        </div>
      {/if}

      <div>
        <label class="block text-sm font-medium text-gray-700 mb-1">Observações pedagógicas (opcional)</label>
        <textarea bind:value={m_notes} rows="3" placeholder="Objetivos do aluno, histórico anterior, preferências de horário…"
          class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100 resize-none"></textarea>
      </div>

    </div>

    <div class="flex justify-between">
      <button type="button" on:click={() => step = 1}
        class="rounded-lg border border-gray-200 px-5 py-2.5 text-sm font-medium text-gray-600 hover:bg-gray-50 transition-colors">
        ← Voltar
      </button>
      <button type="button" disabled={!step2Valid} on:click={() => { p_first_due = defaultFirstDue(m_billing_day); step = 3; }}
        class="rounded-lg bg-blue-600 px-6 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-blue-700 disabled:opacity-40 disabled:cursor-not-allowed transition-colors">
        Próximo →
      </button>
    </div>
  {/if}

  <!-- ====================================================================== -->
  <!-- Etapa 3 — Mensalidades                                                   -->
  <!-- ====================================================================== -->
  {#if !enrolledStudent && step === 3}
    <div class="rounded-xl bg-white p-6 ring-1 ring-gray-100 space-y-5">
      <h2 class="text-xs font-semibold uppercase tracking-wider text-gray-500 border-b border-gray-100 pb-3">Mensalidades</h2>

      <div class="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div>
          <label class="block text-sm font-medium text-gray-700 mb-1">Primeiro vencimento *</label>
          <input type="date" bind:value={p_first_due}
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
          <p class="mt-1 text-xs text-blue-700">
            💡 O pagamento vale pelas aulas do <strong>mês do vencimento</strong> (ex: 20/07 cobre julho).
          </p>
        </div>

        <div>
          <label class="block text-sm font-medium text-gray-700 mb-1">Forma de pagamento *</label>
          <select bind:value={p_billing_type}
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100">
            {#each Object.entries(BILLING_TYPE_LABELS) as [val, lbl]}
              <option value={val}>{lbl}</option>
            {/each}
          </select>
        </div>

        <div>
          <label class="block text-sm font-medium text-gray-700 mb-1">Qtd. de mensalidades *</label>
          <input type="number" bind:value={p_num_invoices} min="1" max="24"
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
        </div>
      </div>

      <!-- Configurações avançadas de cobrança -->
      <details class="rounded-lg border border-gray-100" open>
        <summary class="cursor-pointer select-none px-4 py-3 text-sm font-medium text-gray-600 hover:bg-gray-50">
          Configurações de cobrança (juros, multa, desconto)
        </summary>
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4 p-4 pt-2">
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-1">Juros ao mês (%)</label>
            <input type="number" bind:value={p_interest} min="0" step="0.01" placeholder="Ex: 1,00"
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
          </div>
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-1">Multa por atraso (%)</label>
            <input type="number" bind:value={p_fine} min="0" step="0.01" placeholder="Ex: 2,00"
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
          </div>
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-1">Desconto antecipado (%)</label>
            <input type="number" bind:value={p_discount} min="0" step="0.01" placeholder="Ex: 5,00"
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
          </div>
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-1">Dias antes do vencimento</label>
            <input type="number" bind:value={p_discount_days} min="0" placeholder="Ex: 5"
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
          </div>
        </div>
        <p class="px-4 pb-3 text-xs text-gray-500">
          Sugestão baseada no <strong>CDC art. 52 §1º</strong>: multa máxima 2%,
          juros 1% ao mês e desconto-pontualidade 2%. Você pode alterar — fica
          sob sua responsabilidade.
        </p>
      </details>

      <!-- Resumo de confirmação -->
      <div class="rounded-lg border border-blue-100 bg-blue-50 p-4 space-y-3">
        <p class="text-xs font-semibold uppercase tracking-wider text-blue-600">Confirme os dados antes de salvar</p>

        <div class="grid grid-cols-1 sm:grid-cols-2 gap-y-2 text-sm">
          <div>
            <p class="text-gray-500 text-xs">Aluno</p>
            <p class="font-medium text-gray-800">{summary.aluno}</p>
          </div>
          <div>
            <p class="text-gray-500 text-xs">Responsável financeiro</p>
            <p class="font-medium text-gray-800">{summary.responsavel}</p>
          </div>
          <div>
            <p class="text-gray-500 text-xs">Idioma / Nível</p>
            <p class="font-medium text-gray-800">{summary.idioma} · {summary.nivel}</p>
          </div>
          <div>
            <p class="text-gray-500 text-xs">Frequência</p>
            <p class="font-medium text-gray-800">{summary.frequencia}× por semana</p>
          </div>
          <div>
            <p class="text-gray-500 text-xs">Contrato</p>
            <p class="font-medium text-gray-800">{summary.contrato} · {fmtBrl(summary.valor)}</p>
          </div>
          <div>
            <p class="text-gray-500 text-xs">Início</p>
            <p class="font-medium text-gray-800">{new Date(m_start + 'T12:00:00').toLocaleDateString('pt-BR')}</p>
          </div>
          <div>
            <p class="text-gray-500 text-xs">1º vencimento</p>
            <p class="font-medium text-gray-800">{new Date(p_first_due + 'T12:00:00').toLocaleDateString('pt-BR')}</p>
          </div>
          <div>
            <p class="text-gray-500 text-xs">Mês das aulas (1ª fatura)</p>
            <p class="font-medium text-gray-800 capitalize">{summary.referenceMonth}</p>
          </div>
          <div>
            <p class="text-gray-500 text-xs">Pagamento</p>
            <p class="font-medium text-gray-800">{summary.formaPagamento} · {summary.numFaturas} fatura{summary.numFaturas !== 1 ? 's' : ''}</p>
          </div>
          <div class="col-span-2 border-t border-blue-100 pt-2">
            <p class="text-gray-500 text-xs">Total a gerar</p>
            <p class="text-lg font-bold text-blue-700">{fmtBrl(summary.valor * p_num_invoices)}</p>
          </div>
        </div>
      </div>

      {#if errorMsg}
        <div class="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 ring-1 ring-red-200">
          {errorMsg}
        </div>
      {/if}
    </div>

    <div class="flex justify-between">
      <button type="button" on:click={() => step = 2}
        class="rounded-lg border border-gray-200 px-5 py-2.5 text-sm font-medium text-gray-600 hover:bg-gray-50 transition-colors">
        ← Voltar
      </button>
      <button
        type="button"
        disabled={!step3Valid || saving}
        on:click={submit}
        class="flex items-center gap-2 rounded-lg bg-blue-600 px-6 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-blue-700 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
      >
        {#if saving}
          <svg class="h-4 w-4 animate-spin" fill="none" viewBox="0 0 24 24">
            <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"/>
            <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v4l3-3-3-3V4a10 10 0 100 20v-4l-3 3 3 3v-4a8 8 0 01-8-8z"/>
          </svg>
          Salvando…
        {:else}
          Confirmar matrícula
        {/if}
      </button>
    </div>
  {/if}

  <!-- ====================================================================== -->
  <!-- Etapa 4 — Agenda (opcional)                                             -->
  <!-- ====================================================================== -->
  {#if step === 4 && pendingStudent && !enrolledStudent}
    <div class="rounded-xl bg-white p-6 ring-1 ring-gray-100 space-y-5">
      <div class="border-b border-gray-100 pb-3">
        <h2 class="text-xs font-semibold uppercase tracking-wider text-gray-500">Agenda (opcional)</h2>
        <p class="mt-2 text-sm text-gray-600">
          Matrícula confirmada para <span class="font-semibold text-gray-900">{pendingStudent.name}</span>.
          Quer já deixar a primeira aula ou a agenda fixa agendada?
          Se ainda não combinou horário, use "Pular" — você ainda terá o passo de contrato a seguir.
        </p>
      </div>

      <ScheduleForm
        {teachers}
        {isOwnerOrAdmin}
        currentUserId={$currentUser?.id ?? null}
        fixedStudentId={pendingStudent.id}
        onSuccess={onScheduleSuccess}
      />
    </div>

    <div class="flex justify-end">
      <button type="button" on:click={skipScheduling}
        class="rounded-lg border border-gray-200 px-5 py-2.5 text-sm font-medium text-gray-600 hover:bg-gray-50 transition-colors">
        Pular agendamento →
      </button>
    </div>
  {/if}

  <!-- ====================================================================== -->
  <!-- Etapa 5 — Contrato (opcional)                                          -->
  <!-- ====================================================================== -->
  {#if step === 5 && pendingStudent && !enrolledStudent}
    <div class="rounded-xl bg-white p-6 ring-1 ring-gray-100 space-y-5">
      <div class="border-b border-gray-100 pb-3">
        <h2 class="text-xs font-semibold uppercase tracking-wider text-gray-500">Contrato (opcional)</h2>
        <p class="mt-2 text-sm text-gray-600">
          Matrícula confirmada para <span class="font-semibold text-gray-900">{pendingStudent.name}</span>.
          Quer já gerar e enviar o contrato? Se preferir, pule e crie depois.
        </p>
      </div>

      <!-- Serviço e modalidade -->
      <div>
        <label for="c-service" class="block text-sm font-medium text-gray-700">Descrição do serviço <span class="text-red-500">*</span></label>
        <input id="c-service" type="text" bind:value={c_service_description} required placeholder="ex: Inglês e Espanhol Corporativo"
          class="mt-1.5 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
        <p class="mt-1 text-xs text-gray-400">Aparecerá no título e na Cláusula 1 do contrato</p>
      </div>

      <div>
        <p class="block text-sm font-medium text-gray-700">Modalidade da aula <span class="text-red-500">*</span></p>
        <div class="mt-1.5 space-y-2">
          {#each modalities as m (m.id)}
            <label class="flex cursor-pointer items-center gap-3">
              <input type="radio" bind:group={c_modality} value={m.label} class="h-4 w-4 border-gray-300" />
              <span class="text-sm text-gray-700">{m.label}</span>
            </label>
          {:else}
            <p class="text-sm text-gray-400">Nenhuma modalidade ativa. <a href="/app/settings/modalities" class="underline">Configurar</a></p>
          {/each}
        </div>
      </div>

      <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div>
          <label for="c-duration" class="block text-sm font-medium text-gray-700">Duração da aula</label>
          <div class="mt-1.5 flex items-center gap-2">
            <input id="c-duration" type="number" bind:value={c_session_duration} min="30" max="120" step="15"
              class="w-20 rounded-lg border border-gray-200 px-3 py-2 text-sm text-center focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
            <span class="text-sm text-gray-500">minutos</span>
          </div>
        </div>
        <div>
          <p class="block text-sm font-medium text-gray-700">Formato</p>
          <div class="mt-1.5 flex gap-4">
            <label class="flex cursor-pointer items-center gap-2 text-sm text-gray-700">
              <input type="radio" bind:group={c_format_online} value={true} class="h-4 w-4" /> Online
            </label>
            <label class="flex cursor-pointer items-center gap-2 text-sm text-gray-700">
              <input type="radio" bind:group={c_format_online} value={false} class="h-4 w-4" /> Presencial
            </label>
          </div>
        </div>
      </div>

      <!-- Vigência -->
      <div class="border-t border-gray-100 pt-4">
        <p class="text-xs font-semibold uppercase tracking-wider text-gray-500 mb-3">Vigência</p>
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label for="c-valid-from" class="block text-sm font-medium text-gray-700">Data de início <span class="text-red-500">*</span></label>
            <input id="c-valid-from" type="date" bind:value={c_valid_from} required
              class="mt-1.5 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
            <p class="mt-1 text-xs text-gray-400">Padrão: mesma data da matrícula. Ajuste se contrato foi formalizado em outra data.</p>
          </div>
          <div>
            <label for="c-valid-until" class="block text-sm font-medium text-gray-700">
              Data de término
              <span class="font-normal text-gray-400 ml-1">(vazio = indeterminado)</span>
            </label>
            <input id="c-valid-until" type="date" bind:value={c_valid_until} min={c_valid_from || m_start}
              class="mt-1.5 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
          </div>
        </div>
        <div class="mt-4">
          <label for="c-renewal" class="block text-sm font-medium text-gray-700">Alertar vencimento com antecedência</label>
          <div class="mt-1.5 flex items-center gap-2">
            <input id="c-renewal" type="number" bind:value={c_renewal_alert_days} min="1" max="90"
              class="w-20 rounded-lg border border-gray-200 px-3 py-2 text-sm text-center focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
            <span class="text-sm text-gray-500">dias</span>
          </div>
        </div>
      </div>

      <!-- Financeiro -->
      <div class="border-t border-gray-100 pt-4">
        <p class="text-xs font-semibold uppercase tracking-wider text-gray-500 mb-1">Condições Financeiras</p>
        <p class="text-xs text-gray-400 mb-3">Valor e vencimento vêm da matrícula. Preencha apenas os campos adicionais.</p>
        <div class="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div>
            <label for="c-discount" class="block text-sm font-medium text-gray-700">Desconto pontualidade</label>
            <div class="mt-1.5 flex items-center gap-1.5">
              <input id="c-discount" type="number" bind:value={c_punctuality_discount} min="0" max="20" step="0.5" placeholder="ex: 2"
                class="w-20 rounded-lg border border-gray-200 px-3 py-2 text-sm text-center focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
              <span class="text-sm text-gray-500">%</span>
            </div>
          </div>
          <div>
            <label for="c-interest" class="block text-sm font-medium text-gray-700">Juros por atraso</label>
            <div class="mt-1.5 flex items-center gap-1.5">
              <input id="c-interest" type="number" bind:value={c_interest_rate} min="0" max="10" step="0.5" placeholder="1"
                class="w-20 rounded-lg border border-gray-200 px-3 py-2 text-sm text-center focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
              <span class="text-sm text-gray-500">% / mês</span>
            </div>
          </div>
          <div>
            <label for="c-fine" class="block text-sm font-medium text-gray-700">Multa por atraso</label>
            <div class="mt-1.5 flex items-center gap-1.5">
              <input id="c-fine" type="number" bind:value={c_fine_rate} min="0" max="10" step="0.5" placeholder="2"
                class="w-20 rounded-lg border border-gray-200 px-3 py-2 text-sm text-center focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
              <span class="text-sm text-gray-500">%</span>
            </div>
          </div>
        </div>
      </div>

      <!-- Rescisão -->
      <div class="border-t border-gray-100 pt-4">
        <p class="text-xs font-semibold uppercase tracking-wider text-gray-500 mb-3">Cláusula de Rescisão</p>
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label for="c-fee" class="block text-sm font-medium text-gray-700">Multa por rescisão antecipada</label>
            <div class="mt-1.5 flex items-center gap-2">
              <input id="c-fee" type="number" bind:value={c_cancellation_fee} min="0" max="100" step="5"
                class="w-20 rounded-lg border border-gray-200 px-3 py-2 text-sm text-center focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
              <span class="text-sm text-gray-500">% dos valores vincendos</span>
            </div>
          </div>
          <div>
            <label for="c-notice" class="block text-sm font-medium text-gray-700">Aviso prévio mínimo</label>
            <div class="mt-1.5 flex items-center gap-2">
              <input id="c-notice" type="number" bind:value={c_notice_days} min="0" max="90"
                class="w-20 rounded-lg border border-gray-200 px-3 py-2 text-sm text-center focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
              <span class="text-sm text-gray-500">dias</span>
            </div>
          </div>
        </div>
        <div class="mt-4 rounded-xl border border-orange-200 bg-orange-50 px-4 py-3 text-sm text-gray-700 leading-relaxed">
          <strong>Cláusula gerada:</strong> Rescisão mediante aviso prévio de
          <strong>{c_notice_days} dias</strong>. Multa de <strong>{c_cancellation_fee}%</strong>
          sobre os valores vincendos até o fim da vigência.
        </div>
      </div>

      <!-- Foro e observações -->
      <div class="border-t border-gray-100 pt-4">
        <p class="text-xs font-semibold uppercase tracking-wider text-gray-500 mb-3">Foro e Observações</p>
        <div>
          <label for="c-foro" class="block text-sm font-medium text-gray-700">
            Comarca do Foro
            <span class="font-normal text-gray-400 ml-1">(deixe em branco para usar a cidade da escola)</span>
          </label>
          <input id="c-foro" type="text" bind:value={c_jurisdiction_city} placeholder="ex: São Carlos"
            class="mt-1.5 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100" />
        </div>
        <div class="mt-4">
          <label for="c-notes" class="block text-sm font-medium text-gray-700">Observações adicionais</label>
          <textarea id="c-notes" bind:value={c_notes} rows="3" placeholder="Cláusulas especiais ou condições particulares..."
            class="mt-1.5 w-full resize-none rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100"></textarea>
        </div>
      </div>

      {#if modalities.length === 0}
        <div class="rounded-lg bg-amber-50 px-4 py-3 text-sm text-amber-800 ring-1 ring-amber-200">
          Nenhuma modalidade ativa cadastrada — não é possível criar contrato agora.
          <a href="/app/settings/modalities" class="font-semibold underline">Cadastrar modalidade</a>
          ou
          <button type="button" on:click={finishWithoutContract}
            class="font-semibold underline hover:text-amber-900">pular este passo</button>.
        </div>
      {/if}

      {#if errorMsg}
        <div class="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 ring-1 ring-red-200">{errorMsg}</div>
      {/if}
    </div>

    <!-- Em mobile: ação primária (Enviar) fica NO TOPO via flex-col-reverse; "Pular"
         vai pro final pra evitar tap acidental. Em desktop (sm+), ordem natural à direita. -->
    <div class="flex flex-col-reverse gap-2 sm:flex-row sm:justify-between">
      <button type="button" on:click={() => step = 4} disabled={!!c_saving_action}
        class="rounded-lg border border-gray-200 px-5 py-2.5 text-sm font-medium text-gray-600 hover:bg-gray-50 disabled:opacity-60 transition-colors">
        ← Voltar
      </button>

      <div class="flex flex-col-reverse gap-2 sm:flex-row sm:gap-2">
        <button type="button" on:click={finishWithoutContract} disabled={!!c_saving_action}
          class="rounded-lg border border-gray-200 px-5 py-2.5 text-sm font-medium text-gray-600 hover:bg-gray-50 disabled:opacity-60 transition-colors">
          Pular / Concluir sem contrato
        </button>
        <button type="button" on:click={() => saveContract('draft')} disabled={!!c_saving_action || modalities.length === 0}
          class="rounded-lg border border-blue-300 bg-white px-5 py-2.5 text-sm font-semibold text-blue-700 hover:bg-blue-50 disabled:opacity-60 disabled:cursor-not-allowed transition-colors">
          {c_saving_action === 'draft' ? 'Salvando…' : 'Salvar como rascunho'}
        </button>
        <button type="button" on:click={() => saveContract('send')} disabled={!!c_saving_action || modalities.length === 0}
          class="rounded-lg bg-blue-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60 disabled:cursor-not-allowed transition-colors">
          {c_saving_action === 'send' ? 'Enviando…' : 'Salvar e enviar para assinatura'}
        </button>
      </div>
    </div>
  {/if}

</div>
