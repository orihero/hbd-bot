import type { TranslationSchema } from "../types";

export const uz: TranslationSchema = {
  common: {
    confirm: "Tasdiqlash",
    cancel: "Bekor qilish",
    save: "Saqlash",
    delete: "Oʻchirish",
    close: "Yopish",
    dismiss: "Yopish",
    retry: "Qayta urinish",
    retrying: "Qayta urinilmoqda…",
    refresh: "Yangilash",
    reload: "Qayta yuklash",
    export: "Eksport",
    exportCsv: "CSV eksport",
    search: "Qidirish",
    send: "Yuborish",
    done: "Tayyor",
    all: "Hammasi",
    yes: "Ha",
    no: "Yoʻq",
    active: "Faol",
    inactive: "Nofaol",
    blocked: "Bloklangan",
    notBlocked: "Bloklanmagan",
    loading: "Yuklanmoqda…",
    loadingApp: "Ilova yuklanmoqda…",
    previous: "Oldingi",
    next: "Keyingi",
    pageOf: "{start}–{end} / {total}",
    pagination: "Sahifalash",
    filters: "Filtrlar",
    filtersCount: "Filtrlar · {count}",
    clearFilters: "Filtrlarni tozalash",
    clearAll: "Hammasini tozalash",
    clearAllFilters: "Barcha filtrlarni tozalash",
    activeFilters: "Faol filtrlar",
    removeFilter: "{field} filtrini olib tashlash: {value}",
    requiredAsterisk: " *",
    usersCount: "{count} ta foydalanuvchi",
    neverMetered: "hisoblanmagan",
    notTracked: "kuzatilmagan",
    unknown: "nomaʼlum",
    justNow: "hozirgina",
    noCreditRow:
      "credit_accounts qatori umuman yoʻq. Bu balans 0 boʻlishidan boshqa gap — qator birinchi hisobdan chiqarish yoki berishda ochiladi.",
    none: "yoʻq",
    any: "Istalgan",
    selectLanguage: "Tilni tanlang",
    switchToDark: "Toʻq mavzuga oʻtish",
    switchToLight: "Yorugʻ mavzuga oʻtish",
    to: "gacha",
    rangeFrom: "{label}: dan",
    rangeTo: "{label}: gacha",
    stats: {
      unavailable: {
        noFxRate: "Valyuta kursi eʼlon qilinmagan",
        noPricePublished: "Qoʻshiq narxi eʼlon qilinmagan",
        mixedCurrencies: "Cheklarda bir nechta valyuta bor",
        notPriced: "Provayder tarifi sozlanmagan",
        noDenominator: "Boʻlish uchun asos yoʻq",
        notInstrumented: "Buni hali hech narsa yozmaydi",
      },
    },
  },

  nav: {
    brandTitle: "Bayram Admin",
    ariaNavigation: "Navigatsiya",
    sections: "Boʻlimlar",
    groupOperations: "Operatsiyalar",
    groupAdministration: "Maʼmuriyat",
    dashboard: "Boshqaruv paneli",
    chats: "Chatlar",
    users: "Foydalanuvchilar",
    generations: "Generatsiyalar",
    audit: "Audit",
    admins: "Administratorlar",
    collapseSidebar: "Yon panelni yigʻish",
    expandSidebar: "Yon panelni yoyish",
    signedInAs: "Tizimga kirgan: {username}, {role}",
    signedInAsPrefix: "Tizimga kirgan",
    signedIn: "Tizimda",
    signOut: "Chiqish",
    signingOut: "Chiqilmoqda…",
    groups: {
      operations: "Operatsiyalar",
      administration: "Maʼmuriyat",
    },
    items: {
      dashboard: "Boshqaruv paneli",
      chats: "Chatlar",
      users: "Foydalanuvchilar",
      generations: "Generatsiyalar",
      billing: "Billing",
      broadcasts: "Xabarnomalar",
      support: "Qoʻllab-quvvatlash",
      config: "Savdo va aksiyalar",
      audit: "Audit",
      admins: "Administratorlar",
    },
    footer: {
      signOut: "Chiqish",
      signingOut: "Chiqilmoqda…",
      signedInAs: "Tizimga kirgan: {username}, {role}",
      signedIn: "Tizimda",
      expandSidebar: "Yon panelni yoyish",
      collapseSidebar: "Yon panelni yigʻish",
    },
  },

  auth: {
    loginTitle: "Hisobingizga kiring",
    loginSubtitle: "Egasi tomonidan berilgan hisob qaydnomasi bilan kiring.",
    loginSubtitleIssued:
      "Egasi tomonidan berilgan hisob qaydnomasi bilan kiring.",
    usernameLabel: "Foydalanuvchi nomi",
    usernamePlaceholder: "operator",
    passwordLabel: "Parol",
    passwordPlaceholder: "Parolni kiriting",
    rememberMe: "Meni 7 kunga eslab qolish",
    rememberUsername: "Foydalanuvchi nomini eslab qolish",
    signIn: "Kirish",
    signingIn: "Kirilmoqda…",
    forgotPassword: "Parolni unutdingizmi?",
    forgotPasswordHint:
      "Operator hisoblari konsol administratorlari tomonidan yaratiladi va tiklanadi. Tizim egasiga murojaat qiling yoki vaqtinchalik hisob olish uchun admin bootstrap CLI vositasidan foydalaning.",
    ownerProvisionedNote: "Hisoblar faqat tizim egasi tomonidan ochiladi.",
    showPassword: "Parolni koʻrsatish",
    hidePassword: "Parolni yashirish",
    invalidCredentials: "Foydalanuvchi nomi yoki parol notoʻgʻri.",
    networkError:
      "Server bilan aloqa oʻrnatib boʻlmadi. Internet ulanishini tekshiring.",
    rateLimited:
      "Urinishlar soni juda koʻp. Birozdan keyin qayta urinib koʻring.",

    consoleTitle: "Bayram — Tabriklar, Qoʻshiqlar boshqaruv konsoli",
    consoleDescription:
      "Bayram — Tabriklar, Qoʻshiqlar uchun mijozlarga xizmat koʻrsatish, qoʻshiqlar generatsiyasi quvuri, audit jurnali va tizim sozlamalari.",
    featurePipelineTitle: "Toʻliq jarayon zanjiri",
    featurePipelineDesc:
      "Qoʻshiq matnini tayyorlash, audio sintezi va yetkazib berish holatini real vaqtda kuzatib boring.",
    featureAuditTitle: "Toʻliq audit jurnali",
    featureAuditDesc:
      "Har bir operator harakati kriptografik HMAC tamgʻasi bilan imzolanadi va butunligi tekshiriladi.",
    featurePrivacyTitle: "Maxfiylik himoyasi",
    featurePrivacyDesc:
      "Mijozlarning shaxsiy maʼlumotlari odatiy holatda yashiriladi va qatʼiy qayta autentifikatsiya orqali ochiladi.",

    changePasswordTitle: "Parolingizni oʻzgartiring",
    changePasswordSubtitle:
      "Davom etishdan oldin hisobingiz parolini yangilashingiz kerak.",
    changePasswordForcedTitle: "Yangi parol yarating",
    changePasswordForcedNote:
      "Ushbu hisob vaqtinchalik parol bilan yaratilgan. U almashtirilmaguncha boshqa barcha yoʻllar — jumladan chiqish ham — 403 xatosini beradi, shuning uchun davom etish uchun yangi parol tanlang.",
    changePasswordRegularNote:
      "Yangi parol avvalgi barcha faol seanslarni yakunlaydi.",
    currentPasswordLabel: "Joriy parol",
    currentPasswordPlaceholder: "Joriy vaqtinchalik parol",
    newPasswordLabel: "Yangi parol",
    newPasswordPlaceholder: "Kamida {min} ta belgi",
    confirmPasswordLabel: "Yangi parolni tasdiqlang",
    confirmPasswordPlaceholder: "Yangi parolni qayta kiriting",
    passwordRequirements:
      "Kamida 12 ta belgi: katta va kichik harflar, raqamlar hamda maxsus belgilar.",
    passwordTooShort: "Parol kamida {min} ta belgidan iborat boʻlishi kerak.",
    passwordsDoNotMatch: "Parollar mos kelmadi.",
    updatePassword: "Parolni yangilash",
    updatingPassword: "Parol yangilanmoqda…",
    updateAndContinue: "Yangilash va konsolga oʻtish",
    signOut: "Chiqish",

    login: {
      title: "Hisobingizga kiring",
      subtitle: "Egasi tomonidan berilgan hisob qaydnomasi bilan kiring.",
      username: "Foydalanuvchi nomi",
      password: "Parol",
      rememberMe: "Foydalanuvchi nomini eslab qolish",
      forgotPassword: "Parolni unutdingizmi?",
      resetHint: "Parolni tiklash uchun egasiga murojaat qiling.",
      signIn: "Kirish",
      signingIn: "Kirilmoqda…",
      ownerProvisionedNote: "Hisoblar faqat tizim egasi tomonidan ochiladi.",
      showPassword: "Parolni koʻrsatish",
      hidePassword: "Parolni yashirish",
    },
    console: {
      heroTitle: "Bayram tugʻilgan kun qoʻshiqlari boti operator konsoli",
      heroDescription:
        "Buyurtmalar, matnlar, generatsiyalar va yetkazib berish — bir joyda. Nima ishlagani, nima xato bergani va hali kimnidir kutayotganini koʻrish uchun tizimga kiring.",
    },
    passwordChange: {
      forcedTitle: "Yangi parol yarating",
      title: "Parolingizni oʻzgartiring",
      forcedNote:
        "Ushbu hisob vaqtinchalik parol bilan yaratilgan. U almashtirilmaguncha boshqa barcha yoʻllar — jumladan chiqish ham — 403 xatosini beradi, shuning uchun davom etish uchun yangi parol tanlang.",
      regularNote: "Yangi parol avvalgi barcha faol seanslarni yakunlaydi.",
      currentPassword: "Joriy parol",
      currentPlaceholder: "Joriy vaqtinchalik parol",
      newPassword: "Yangi parol",
      newPlaceholder: "Kamida {min} ta belgi",
      confirmPassword: "Yangi parolni tasdiqlang",
      confirmPlaceholder: "Yangi parolni qayta kiriting",
      tooShort: "Juda qisqa — kamida {min} ta belgi boʻlishi kerak.",
      minLengthHint: "Kamida {min} ta belgidan iborat boʻlishi kerak.",
      mismatched: "Kiritilgan parollar bir-biriga mos kelmadi.",
      updateAndContinue: "Yangilash va konsolga oʻtish",
      submit: "Parolni yangilash",
      updating: "Parol yangilanmoqda…",
    },
  },

  dashboard: {
    title: "Bayram boshqaruv paneli",
    overviewTitle: "Boshqaruv paneli",
    subtitle: "Asosiy xulosa va operatsion telemetriya.",
    chartWindowAria: "Grafik davri",
    sectionTabsAria: "Boshqaruv paneli boʻlimi",
    figureWindowAria: "Koʻrsatkich oynasi",
    cardPeriodAria: "{label} davri",
    unreported: "maʼlumot berilmagan",
    refreshMetrics: "Metrikalarni yangilash",

    balanceHealthy: "API balansi barqaror",
    balanceLow: "Provayder balansi past",
    balanceCritical: "Provayder balansi kritik holatda",
    balancesUnavailable: "balanslar mavjud emas",
    balancesNotPolled: "balanslar soʻralmadi",
    balancesNotPolledTitle:
      "Ushbu konfiguratsiyada hech qaysi provayder balans hisobotini bermaydi.",
    fxUnavailable: "valyuta kursi mavjud emas",
    fxNoRate: "valyuta kursi eʼlon qilinmagan",
    fxRate: "1 USD = {rate} soʻm",
    fxSubtitle: "{span} · {rate} UZS/$",

    periods: {
      today: "Bugun",
      week: "Hafta",
      month: "Oy",
      year: "Yil",
      all: "Hammasi",
    },
    periodsMini: {
      today: "K",
      week: "H",
      month: "O",
      year: "Y",
    },
    groups: {
      audience: "Auditoriya",
      finances: "Moliya",
      vendor: "Provayderlar",
      performance: "Samaradorlik",
      charts: "Grafiklar",
    },
    header: {
      allTime: "butun davr",
      allTimeTo: "{date} gacha butun davr",
      to: "{date} gacha",
    },
    componentState: {
      ok: "OK",
      degraded: "buzilgan",
      notProbed: "tekshirilmagan",
    },
    subjects: {
      audience: "Auditoriya",
      finances: "Moliya",
      planBook: "Rejalar kitobi",
      performance: "Samaradorlik",
      vendorSpend: "Provayder xarajatlari va balanslari",
      vendorDetail: "Provayder tafsilotlari",
      customerLists: "Mijozlar roʻyxatlari",
    },
    figures: {
      heading: "Koʻrsatkichlar",
      planBook: "Rejalar kitobi",
      interfaceLanguage: "Interfeys tili",
      identifiedCustomers: "Aniqlangan mijozlar",
      activeAccounts: {
        title: "Faol hisoblar",
      },
      planUtilisation: {
        title: "Rejalar qanchalik toʻliq ishlatilgan",
      },
      planLiability: {
        title: "Rejalar hali nima qarzdor",
      },
      vendorBalances: {
        title: "Provayder balanslari",
      },
      pollerFreshness: {
        title: "Soʻrov yangiligi",
      },
      songConsumption: {
        title: "Bitta qoʻshiq nima sarflaydi",
      },
      costProvenance: {
        title: "Narx qanday belgilangan",
      },
      channels: {
        heading: "Marketing kanallari",
        subtitle: "Telegram deep linklaridan kelgan trafik (?start=channel yoki utm_source=channel)",
        emptyTitle: "Kanallar boʻyicha trafik yoʻq",
        emptyMessage: "Foydalanuvchilar kanal havolalari orqali (masalan, https://t.me/<bot>?start=utm_source_kanal yoki ?start=kanal) botga kirganda maʼlumotlar bu yerda koʻrinadi.",
        colChannel: "Kanal",
        colClicks: "Oʻtishlar",
        colNewUsers: "Yangi foydalanuvchilar",
        colOnboarded: "Onbording",
        colOrders: "Qoʻshiqlar",
        colPaying: "Toʻlovchilar",
        colRevenue: "Tushum",
        colConversion: "Konv. %",
      },
    },
    note: {
      noCorrelationId: "correlation id yoʻq",
      deniedTitle: "{subject} bu rolga koʻrinmaydi",
      deniedMessage: "Rolingiz bu boʻlimni oʻqiy olmaydi.",
      driftTitle: "{subject}: bu yigʻilma serverning javobini tushunmaydi",
      refusedTitle: "{subject}: server bu soʻrovni rad etdi",
      refusedMessage: "{message} Oynani yoki qadamni toraytiring.",
      staleTitle: "{subject} yangilanishdan toʻxtadi",
      staleMessage:
        "{message} Quyidagi raqamlar — oxirgi muvaffaqiyatli javob.",
      offlineTitle: "{subject} API bilan bogʻlana olmadi",
      failedTitle: "{subject} yuklanmadi",
    },
    balances: {
      unavailable: "balanslar mavjud emas",
      notPolled: "balanslar soʻralmadi",
      notPolledTitle:
        "Ushbu konfiguratsiyada hech qaysi provayder balans hisobotini bermaydi.",
    },
    gemini: {
      heading: "Gemini xarajati",
      monthLabel: "Gemini xarajati · shu oy (taxminiy)",
      monthSub: "{songs} ta qoʻshiq · bugun {today}",
      outOfCredit: "Gemini krediti tugadi — renderlar ElevenLabs'ga oʻtadi. AI Studio'da toʻldiring.",
      estimateHint: "Soʻrov boshiga narximiz boʻyicha taxmin; Google balansni koʻrsatmaydi.",
      spendLabel: "Gemini xarajati · {period}",
      notPriced: "chaqiruvlar bor, narxlanmagan",
    },
    fx: {
      rate: "1 USD = {rate} soʻm",
    },
    cards: {
      totalUsers: {
        label: "Jami foydalanuvchilar",
        title: "Jami foydalanuvchilar",
        subtitle: "botga murojaat qilganlar",
      },
      newUsers: {
        label: "Yangi foydalanuvchilar",
        title: "Yangi foydalanuvchilar",
        subtitle: "davrdagi ilk murojaatlar",
      },
      activeUsers: {
        label: "Faol foydalanuvchilar",
        title: "Faol foydalanuvchilar",
        subtitle: "suriluvchi oyna, kalendar emas",
      },
      churn: {
        label: "Yoʻqotish (churn)",
        title: "Yoʻqotish (churn)",
        subtitle: "davrda botni bloklaganlar",
      },
      barred: {
        label: "Operator bloklaganlar",
        title: "Operator bloklaganlar",
        subtitle: "admin bloklash belgisi",
      },
      totalRevenue: {
        label: "Tushum",
        title: "Tushum",
        subtitle: "qayd etilgan tushumlar",
      },
      topups: {
        label: "Sotilgan toʻlovlar",
        title: "Sotilgan toʻlovlar",
        subtitle: "summa hisoblanmagan",
      },
      vendorSpend: {
        label: "Provayder xarajatlari",
        title: "Provayder xarajatlari",
        subtitle: "hisoblangan provayder chaqiruvlari",
      },
      costPerSong: {
        label: "Bitta qoʻshiq tannarxi",
        title: "Bitta qoʻshiq tannarxi",
        subtitle: "barcha provayderlar boʻyicha oʻrtacha",
      },
      mrr: {
        label: "MRR",
        title: "MRR",
        subtitle: "tushum − xarajat, davr",
      },
      arr: {
        label: "ARR",
        title: "ARR",
        subtitle: "sof, yillik hisoblangan",
      },
      vendorBalance: {
        label: "Provayderlar balansi",
        title: "Provayderlar balansi",
        subtitle: "barcha API boʻyicha umumiy balans",
      },
      songsRemaining: {
        label: "Qolgan qoʻshiqlar",
        title: "Qolgan qoʻshiqlar",
        subtitle: "balans qoldigʻidan hisob-kitob",
      },
      medianSongTime: {
        label: "Oʻrtacha ijro vaqti",
        title: "Oʻrtacha ijro vaqti",
        subtitle: "buyurtmadan yetkazishgacha",
      },
      songsDelivered: {
        label: "Davrdagi qoʻshiqlar",
        title: "Davrdagi qoʻshiqlar",
        subtitle: "tayyor audio yozuvlar",
      },
      musicRenders: {
        label: "Musiqa generatsiyalari",
        title: "Musiqa generatsiyalari",
        subtitle: "provayder chaqiruvlari, qayta urinishlar bilan",
      },
      musicRenderTime: {
        label: "Musiqa yaratish vaqti",
        title: "Musiqa yaratish vaqti",
        subtitle: "faqat kompozitsiya yaratish",
      },
      systemStatus: {
        label: "Tizim holati",
        title: "Tizim holati",
        subtitle: "tekshirilgan komponentlar",
      },
    },
    cardCaptions: {
      spendAllPriced: "{count} ta provayder chaqiruvi, barchasi narxlangan",
      spendPartialPriced: "{calls} ta chaqiruvdan {costed} tasi narxlangan",
      fakeCallsExcluded: " · {count} ta sinov chaqiruvi chiqarib tashlandi",
      cpsAllAttributed: "{count} ta yetkazildi, barchasi hisoblandi",
      cpsPartialAttributed: "{delivered} tadan {attributed} tasi hisoblangan",
      runRateRevCost: "tushum − xarajat, {span}",
      runRateNetAnnual: "sof × 365 ÷ {span}",
    },
    charts: {
      signups: {
        title: "Roʻyxatdan oʻtishlar",
        sub: "bitta nuqta = bitta davr",
        subWeekend: "nuqta = davr · ochiq = dam olish kuni",
      },
      revcost: {
        title: "Tushum va xarajat",
        sub: "quyuq = tushum · och = xarajat",
      },
      delivered: {
        title: "Yetkazilgan qoʻshiqlar",
        sub: "bitta ingichka chiziq = bitta davr",
      },
      cps: {
        title: "Qoʻshiq tannarxi",
        sub: "bitta boʻlim = 1 sent",
      },
      costsplit: {
        title: "Xarajat qayerga ketadi",
        sub: "bitta belgi = {amount}",
        subPending: "bitta belgi = qatʼiy dollar qadami",
      },
      funnel: {
        title: "Buyurtmalar qayerda toʻxtaydi",
        sub: "bitta pogʻona = {count} ta buyurtma · uzuq chiziq — chiqib ketish",
        subOne: "bitta pogʻona = bitta buyurtma · uzuq chiziq — chiqib ketish",
        subPending:
          "bitta pogʻona = qatʼiy sondagi buyurtma · uzuq chiziq — chiqib ketish",
      },
      grans: {
        hourly: "Soatlik",
        daily: "Kunlik",
        weekly: "Haftalik",
        monthly: "Oylik",
      },
    },
  },

  chats: {
    title: "Chatlar",
    subtitle:
      "Mijoz muloqotlari, bot ekranlari, qayta chaqiruvlar va media yozuvlari.",
    searchPlaceholder:
      "Foydalanuvchi nomi, ism, telefon yoki ID boʻyicha qidirish...",
    clearSearch: "Qidiruvni tozalash",
    filterStatus: "Holati boʻyicha filtrlash",
    refresh: "Yangilash",
    emptyListTitle: "Faol suhbatlar yoʻq",
    emptyListMessage:
      "Qidiruvingizga yoki tanlangan filtrga mos chatlar topilmadi.",
    noThreadsFound: "Chatlar topilmadi",
    noThreadsSearchHint: "Qidiruv soʻzlarini oʻzgartirib koʻring.",
    noThreadsEmptyHint: "Mijozlar bilan muloqotlar shu yerda paydo boʻladi.",
    selectConversation: "Suhbatni tanlang",
    selectConversationHint:
      "Tafsilotlarni koʻrish uchun chapdagi roʻyxatdan muloqotni tanlang.",
    noChatSelectedTitle: "Muloqotni tanlang",
    noChatSelectedMessage:
      "Xabarlar tarixi va mijoz profilini koʻrish uchun chap tomondan suhbatni tanlang.",
    noMessagesYet: "Ushbu foydalanuvchi uchun xabarlar hali yozilmagan",
    noMessagesHint:
      "Kiruvchi va chiquvchi xabarlar avtomatik tarzda qayd etiladi.",
    sectionTranscript: "Xabarlar tarixi",
    sectionProfile: "Mijoz profili",
    openUserDetails: "Foydalanuvchi tafsilotlarini ochish",
    viewProfile: "Foydalanuvchi profili",
    backToList: "Suhbatlarga qaytish",
    senderCustomer: "Mijoz",
    senderBot: "Bayram",
    customer: "Mijoz",
    bayramBot: "Bayram",
    wizardStep: "bosqich: {step}",
    buttonCallback: "🔘 Tugma callback:",
    audioPreview: "Audio xabar",
    songPreview: "Tugʻilgan kun qoʻshigʻi namunasi",
    voiceNote: "Ovozli xabar",
    voiceMessage: "Ovozli xabar",
    truncatedNote: "Eslatma: Matn uzunlik chegarasi tufayli qisqartirildi.",
    inputPlaceholder: "Xabar yozing…",
    sendButton: "Yuborish",
    audioMessage: "🎵 Audio xabar",
    callback: "🔘 Callback: {data}",
    media: "(media)",
    badgeAudioMessage: "🎵 Audio xabar",
    badgeVoiceNote: "🎤 Ovozli xabar",
    badgeButtonTap: "🔘 Tugma: {action}",
    messagesCount: "Xabarlar: {count}",
    tgId: "TG ID: {id}",
    userFallbackName: "Foydalanuvchi #{id}",
  },

  users: {
    title: "Foydalanuvchilar",
    stats: {
      accounts: "Hisoblar",
      reachable: "Yuborish mumkin",
      blocked: "Biz bloklaganlar",
      botBlocked: "Botni bloklaganlar",
    },
    paginationSubtitle:
      "{total} ta foydalanuvchidan {start}–{end} koʻrsatilmoqda",
    searchLabel: "Foydalanuvchilarni qidirish",
    searchPlaceholder: "Telegram ID, username, telefon yoki ism boʻyicha qidirish…",
    searchHint:
      "Telegram ID, username, telefon raqami, ism yoki familiya boʻyicha qidiradi.",
    noMatchHint:
      "Telegram ID, username, telefon raqami yoki ism boʻyicha qidirib koʻring.",
    subject: "Maʻlumotnoma",
    notes: {
      forbiddenMessage:
        "Rolingiz /api/users ni oʻqiy olmaydi. Yozuvlar bor — bu hisobga ularni roʻyxatlashga ruxsat yoʻq.",
      sessionEndedMessage:
        "{message} Sessiya cookieʻsi yoʻqolgan, shuning uchun qaytishning yagona yoʻli — qayta kirish.",
      refusedFiltersMessage:
        "{message} Qayta soʻrash javobni oʻzgartirmaydi — u aytgan filtrni tozalang yoki toraytiring.",
    },
    filtersAria: "Foydalanuvchi filtrlari",
    tableCaption: "Foydalanuvchilar, eng yangi hisobdan boshlab",
    chips: {
      query: "Qidiruv tarkibida",
      blocked: "Bloklangan",
      creditBalance: "Kredit balansi",
      language: "Til",
      createdFrom: "Hisob yaratilgan sana (dan)",
      createdBefore: "Hisob yaratilgan sana (gacha)",
      aboveZero: "noldan katta",
      zeroOrNever: "nol yoki hech qachon hisoblanmagan",
      languageJoin: " yoki ",
    },
    hints: {
      blocked: "“Istalgan” hammani soʻraydi: parametr yoʻq, false emas.",
      language:
        "Bir vaqtda bir nechtasi yoqilishi mumkin: parametr takrorlanadi va API buni YOKI deb oʻqiydi.",
      accountCreated:
        "Yarim ochiq oraliq, sizning vaqt mintaqangizda: “gacha” tanlangan kunni toʻliq qamrab oladi.",
    },
    subtitles: {
      reading: "Maʻlumotnoma oʻqilmoqda…",
      failed: "Maʻlumotnomani oʻqib boʻlmadi.",
      onThisPage: "Bu sahifada: {count}.",
      onThisPageSorted:
        "Bu sahifada: {count}. Jami yoʻq: bu tartib va sanoqni birga soʻrab boʻlmaydi.",
      accounts: "Hisoblar: {total}.",
      accountsFiltered: "Bu filtrlarga mos hisoblar: {total}.",
    },
    sort: {
      descending:
        "“{column}” boʻyicha saralash — avval eng kattasi yoki eng yangisi",
      ascending:
        "“{column}” boʻyicha saralash — avval eng kichigi yoki eng eskisi",
      clear:
        "“{column}” boʻyicha saralashni bekor qilib, “avval eng yangi hisoblar” tartibiga qaytish",
    },
    segment: {
      heading: "Kengaytirilgan segment",
      description:
        "Auditoriyani server eʻlon qiladigan maydonlardan yigʻing. Har bir qoida yuqoridagi tezkor filtrlar bilan VA orqali birlashadi, va oʻsha auditoriyani toʻgʻridan-toʻgʻri xabarnomaga uzatish mumkin.",
      builderLabel: "Auditoriya qoidalari",
    },
    audience: {
      counting: "Auditoriya sanalmoqda…",
      matched: "Bu segmentga mos hisoblar: {count}",
      reachable:
        "Ulardan {reachable} tasiga xabar yetadi. Biz bloklaganlar: {blocked}; botni bloklaganlar: {botBlocked} — bu ikki guruh kesishadi, ularni qoʻshib boʻlmaydi.",
      quickFiltersExcluded:
        "Bu son faqat segmentniki: yuqoridagi tezkor filtrlar unga kirmaydi.",
      failed: "Auditoriyani sanab boʻlmadi. {message}",
      forbidden: "Rolingiz auditoriyani sanay olmaydi.",
    },
    broadcast: {
      action: "Bu foydalanuvchilarga xabar yozish",
      ariaSegment:
        "Bu foydalanuvchilarga xabar yozish — xabarnoma ustasini shu segment bilan ochish",
      ariaEveryone:
        "Bu foydalanuvchilarga xabar yozish — xabarnoma ustasini segmentsiz, yaʻni barcha hisoblar boʻyicha ochish",
      blockedByQuickFilters:
        "Bu foydalanuvchilarga xabar yozish — mavjud emas: xabarnoma auditoriyasi bu segment. Bu koʻrinishni xabarnomaga oʻtkazish uchun tezkor filtrlarni tozalang yoki ularni segment qoidalari sifatida yozing.",
    },
    range: {
      loadingNext: "Keyingi sahifa yuklanmoqda",
      loading: "Foydalanuvchilar yuklanmoqda",
      noneLoaded: "Foydalanuvchilar yuklanmadi",
      none: "Foydalanuvchilar yoʻq",
      noneMatching: "Mos foydalanuvchilar yoʻq",
      ofTotal: " / {total}",
      onThisPage: "Bu sahifada foydalanuvchilar: {count}{total}",
      numbered: "{start}–{end}{total}",
    },
    atLeast: "{count}+",
    table: {
      user: "Foydalanuvchi",
      language: "Til",
      orders: "Buyurtmalar",
      paid: "Toʻlangan",
      credits: "Kreditlar",
      standing: "Holati",
      lastOrder: "Oxirgi buyurtma",
      firstContact: "Ilk murojaat",
      noOrders: "buyurtmalar yoʻq",
      noUsername: "yuzer yoʻq",
    },
    standing: {
      blocked: "Bloklangan",
      notBlocked: "Bloklanmagan",
    },
    empty: {
      noUsers: "Foydalanuvchilar hali yoʻq",
      noMatching: "Filtrlarga mos foydalanuvchilar yoʻq",
      noUsersHint:
        "Qator odam botga birinchi marta yozgan paytda paydo boʻladi — sanash mumkin boʻlgan roʻyxatdan oʻtish hodisasi yoʻq.",
      unmatchable:
        "“{query}” tarkibida Telegram id da boʻlishi mumkin boʻlmagan belgilar bor. {hint}",
    },
    filter: {
      blocked: "Bloklanganlik",
      creditBalance: "Kredit balansi",
      aboveZero: "Noldan koʻp",
      zeroOrNever: "Nol yoki berilmagan",
      botLanguage: "Bot tili",
      accountCreated: "Hisob yaratilgan sana",
    },
    detail: {
      customer: "Mijoz",
      customerSubtitle:
        "Ularning profili, buyurtmalari, toʻlov imkoniyatlari va joriy qoralamasi.",
      viewChatHistory: "Chatlar tarixini koʻrish",
      grantCredits: "Kredit berish",
      block: "Bloklash",
      unblock: "Blokdan chiqarish",
      profile: "Profil",
      standing: "holati",
      firstContact: "ilk murojaat",
      uiLanguage: "interfeys tili",
      photo: "rasm",
      firstName: "ism",
      lastName: "familiya",
      username: "@username",
      phone: "telefon",
      phoneShared: "telefon ulashilgan",
      firstOrder: "ilk buyurtma",
      lastOrder: "oxirgi buyurtma",
      wizardSession: "Vizard sessiyasi",
      acquisitionChannel: "jalb qilish kanali",
    },
    profileStanding: {
      onFile: "profil bor",
      onFileHint:
        "user_profiles qatori mavjud. Uning ustunlari bu yerda maskalangan; ochiq matn sabab, qayta tasdiq va audit qatorini talab qiladi.",
      absentWithOrders: "profil qatori yoʻq",
      absentWithOrdersHint:
        "Bu mijoz buyurtma bergan, lekin hozir user_profiles qatori yoʻq. /forget oʻsha qatorni OʻCHIRADI va jadvalda saqlash muddati yuritilmaydi, shuning uchun oʻchirish ham, hech qachon olinmagan profil ham xuddi shunday koʻrinadi. Bu yerdan ikkalasini ajratib boʻlmaydi.",
      absent: "hech qachon onbording qilmagan",
      absentHint:
        "Na user_profiles qatori, na buyurtmalar bor. Deyarli aniq birinchi murojaatdan nariga oʻtmagan odam — lekin buyurtmalari allaqachon oʻchirilgan oʻchirilgan hisob ham shunday koʻrinadi.",
    },
    profileAria: "kontakt profili",
    identityNotes: {
      firstContact:
        "Bu hisob botga birinchi marta qachon yozgani — birinchi buyurtma EMAS. Uni buyurtma deb oʻqish hisob yoshini kamaytirib koʻrsatadi.",
      uiLanguage: "Bot ular bilan qaysi tilda gaplashadi.",
      photo:
        "BIZ ularning rasmini oxirgi marta qachon olganimiz, ular uni qachon oʻzgartirgani emas. `hasAvatar` — saqlangan fayl haqidagi daʼvo, uning holati haqida emas; shuning uchun sarlavhada monogramma chiqadi.",
      username:
        "Mijoz oʻzi tanlagan va istalgan payt oʻzgartira oladigan taxallus. Barqaror identifikator ham, ism ham emas.",
      phone:
        "Maskada mamlakat kodi ataylab yoʻq. Raqamning oʻzi hech qaysi rolda simdan oʻtmaydi — uni faqat ochish beradi.",
      phoneShared:
        "Mijoz Telegramdagi “kontakt ulashish” tugmasini qachon bosgani. Boʻsh boʻlsa — hech qachon bosmagan.",
      acquisitionChannel:
        "Ushbu hisobning ilk /start murojaatida qayd etilgan marketing trafigi kanali parametri.",
    },
    ordersPanel: {
      noun: "bu mijozning buyurtmalari",
      caption: "Bu mijozning buyurtmalari, eng yangisidan",
      nonePage: "Bu sahifada buyurtmalar yoʻq",
      noneAtAll: "Hech qanday holatda buyurtma yoʻq.",
      goBackPage: "Oldingi sahifada qatorlar bor. Unga qayting.",
      neverConfirmed:
        "Bu hisobda users qatori bor, demak u botga yozgan — shunchaki hech qachon buyurtmani tasdiqlamagan.",
      order: "buyurtma",
      credits: "kreditlar",
      assets: "materiallar",
      delivered: "yetkazilgan",
      correlationId: "correlation id",
    },
    creditsPanel: {
      noun: "bu mijozning kredit daftari",
      caption: "Bu hisobning kredit harakatlari, eng yangisidan",
      movement: "harakat",
      kind: "turi",
      reason: "sabab",
      order: "buyurtma",
      actor: "kim",
      when: "qachon",
      idempotencyKey: "idempotentlik kaliti",
    },
    wizard: {
      title: "Sehrgar sessiyasi",
      aria: "sehrgar sessiyasi",
      noun: "sehrgar qoralamasi",
      nothingChosen: "Hali hech narsa tanlanmagan.",
      noTextFields: "Bu qoralamada matn maydonlari yoʻq.",
      noDraft:
        "Bu Telegram id ostida qoralama yoʻq. Yo odam sehrgar oʻrtasida emas, yo sessiya muddati tugab, tashlab ketilgan qoralamalarni tozalash uni olib ketgan. Ikkalasi ham xato emas.",
      noStepRecorded: "qadam yozilmagan",
      step: "qadam",
      presenceOnly:
        "Faqat mavjudligi va uzunliklari. Qoralamaning matni bu simdan hech qaysi rolda oʻtmaydi va uning ortida ochish yoʻnalishi yoʻq — tashlab ketilgan sessiya uchun bu yagona mavjud nusxa.",
    },
    detailNouns: {
      record: "bu mijozning yozuvi",
      grant: "berish",
    },
    notFound: {
      badIdTitle: "Bu Telegram user id emas",
      badIdMessage: "Bu manzil uni nomlamaydi.",
      missingMessage: "Bu Telegram id ostida yozuv saqlanmagan.",
    },
    orderSummaryLine: "buyurtmalar: {orders} · toʻlangan: {paid} · {language}",
    blockedBanner: "Bu hisobni bot rad etadi.",
    ableToOrder: "buyurtma bera oladi",
    blockedShort: "bloklangan",
    reasonRefPlaceholder: "SUP-1423",
    credits: {
      title: "Kreditlar daftari",
      balance: "balans",
      currentBalance: "Joriy balans: {balance} kredit",
      projected: "kutilayotgan",
      rendersInFlight: "jarayondagi generatsiyalar",
      lifetimeGranted: "jami berilgan kreditlar",
      balanceHint:
        "Saqlangan balans — daftar uni qanday tutsa, shundayligicha.",
      projectedHint:
        "Bot bu mijozga ayni damda nima deyishi: saqlangan balans va muddati kelgan, lekin hali chiqarilmagan davriy nafaqa.",
      inFlightHint:
        "Bu hisob hali yopmagan yechimlar, hisob-kitob imtiyoz oynasi ichida. Bu yerdagi yagona raqam, u krediti bor mijozga nega rad javob berilganini tushuntiradi.",
      lifetimeHint:
        "Hech qachon qoʻshilgan barcha kreditlar, davriy nafaqalar bilan birga — bu hisobga allaqachon kompensatsiya berilganmi, daftarni oʻqimasdan.",
      allowanceHint:
        "Bu hisob uchun chiqarilgan oxirgi davriy nafaqa oynasi. Boʻsh boʻlishining ikki sababi bor — hisob qatori yoʻq yoki nafaqa hech qachon boʻlmagan — va yonidagi balans ularni ajratib beradi.",
      noAccountTitle: "Kredit hisobi yoʻq",
      noAccountMessage:
        "Bu yerda hech narsa berilmagan, sarflanmagan yoki qaytarilmagan — harakat qiladigan hisob qatorining oʻzi yoʻq.",
      nothingMovedTitle: "Bu sahifada harakat yoʻq",
      nothingMovedMessage: "Hisob bor; tarixining bu sahifasi boʻsh.",
      allowancePeriod: "limit davri",
    },
    orders: {
      title: "Buyurtmalar",
      state: "holati",
      recipient: "qabul qiluvchi",
      paid: "toʻlangan",
      failure: "xatolik",
      created: "yaratilgan",
      historySummary:
        "Jami tarixda {delivered} ta yetkazilgan va {failed} ta bekor qilingan — sahifadan emas, server tomonidan hisoblangan.",
    },
    blockDialog: {
      blockTitle: "Ushbu hisobni bloklash",
      unblockTitle: "Ushbu hisobni blokdan chiqarish",
      blockConfirm: "{subject}ni bloklash",
      unblockConfirm: "{subject}ni blokdan chiqarish",
      blocking: "Bloklanmoqda…",
      unblocking: "Blokdan chiqarilmoqda…",
    },
    grantDialog: {
      title: "Kredit berish",
      confirm: "{subject}ga {count} ta {unit} berish",
      granting: "Berilmoqda…",
      creditsLabel: "kreditlar (majburiy)",
    },
  },

  generations: {
    title: "Generatsiyalar",
    stats: {
      attempts: "Urinishlar",
      passRate: "Tasdiqlanganlar ulushi",
      checked: "Tekshirilgan",
    },
    paginationSubtitle: "{total} ta urinishdan {start}–{end} koʻrsatilmoqda",
    subtitleAll: "render jurnalida {count} ta urinish",
    subtitleFiltered: "filtrlarga mos {count} ta urinish",
    searchPlaceholder: "Urinish ID yoki korrelyatsiya ID boʻyicha qidirish…",
    subjects: {
      ledger: "Generatsiyalar jurnali",
      attempt: "Bu urinish",
    },
    subtitleAllOne: "Generatsiyalar jurnalida {count} ta urinish",
    subtitleFilteredOne: "Bu filtrlarga {count} ta urinish mos keladi",
    countNotRequested: "son soʻralmagan",
    filtersAria: "Generatsiya filtrlari",
    tableCaption: "Generatsiya urinishlari, eng yangisidan",
    noVendorCall: "provayderga murojaat boʻlmagan",
    chips: {
      kind: "Turi",
      nameStrategy: "Ism strategiyasi",
      outcome: "Natija",
      hasOrder: "Buyurtmasi bor",
      provider: "Provayder",
      errorCode: "Xato kodi",
      createdFrom: "Yaratilgan (dan)",
      createdBefore: "Yaratilgan (gacha)",
      succeeded: "muvaffaqiyatli",
      failed: "xato",
      orphanedNo: "yoʻq — buyurtmasiz",
    },
    hints: {
      nameStrategy: "Bir vaqtda bitta strategiya — parametr skalyar.",
      provider:
        "Adapterning aniq nomi. Roʻyxatda shu joylashtirish yozadiganlari bor; yangisini qoʻlda kiritish ham mumkin.",
      errorCode: "Quvurning aniq xato kodi, qism satr emas.",
    },
    range: {
      loadingNext: "Keyingi sahifa yuklanmoqda",
      loading: "Urinishlar yuklanmoqda…",
      noneLoaded: "Sahifa yuklanmadi",
      noneOnPage: "Bu sahifada urinishlar yoʻq",
      ofTotal: " / {total}",
      onThisPage: "Bu sahifada urinishlar: {count}{total}",
      numbered: "{start}–{end}{total}",
    },
    notes: {
      sessionEndedMessage:
        "Generatsiyalar jurnalini oʻqishda davom etish uchun qayta kiring. Hech narsa yoʻqolmadi — bu oʻqish, u hech nima yozmadi.",
      forbiddenMessage:
        "Rolingiz buni oʻqiy olmaydi. Qatorlar bor — bu hisobga ularni koʻrishga ruxsat yoʻq.",
      notFoundMessage:
        "{message} Havola boshqa joylashtirishdan boʻlishi mumkin yoki qator tozalashda oʻchirilgan.",
    },
    empty: {
      failedTitle: "Koʻrsatadigan narsa yoʻq",
      failedMessage:
        "Yuqoridagi oʻqish muvaffaqiyatsiz tugadi, shuning uchun jadval boʻsh — sababi filtrlarga bogʻliq emas.",
      noMatchTitle: "Bu filtrlarga hech qanday urinish mos kelmadi",
      noMatchMessage:
        "Quvur qiladigan har bir provayder chaqiruvi bu yerga qator yozadi. Oynani kengaytiring yoki filtrni oling — yuqoridagi chiplar qaysilari yoqilganini aytadi.",
      ledgerEmptyTitle: "Generatsiyalar jurnali boʻsh",
      ledgerEmptyMessage:
        "Hali birorta provayder chaqiruvi yozilmagan. Quvurning har bir urinishi, muvaffaqiyatli yoki yoʻq, shu yerga tushadi.",
    },
    table: {
      created: "Yaratilgan ({zone})",
      kind: "Turi",
      provider: "Provayder",
      sequence: "Ketma-ketlik / urinish",
      outcome: "Natija",
      language: "Til",
      latency: "Kechikish",
      cost: "Narxi",
    },
    kinds: {
      song: "qoʻshiq",
      song_inpaint: "qoʻshiqni tuzatish",
      greeting: "tabrik",
      lyrics: "matn",
      name_preview: "ism koʻrinishi",
      name_verification: "ismni tekshirish",
      cover: "muqova",
    },
    strategies: {
      canonical: "kanonik",
      stripped: "belgilarsiz",
      ascii: "ASCII",
      cyrillic: "kirill",
      hyphenated: "defis bilan",
      phonetic: "fonetik",
    },
    orphanedLabel: "Buyurtmasiz",
    orphanedExplanation:
      "Buyurtma qatori yoʻq: yo bu — buyurtma paydo boʻlishidan oldin chizilgan ism koʻrinishi, yo keyin oʻchirilgan buyurtma. Urinish har holda sozlash uchun saqlanadi va qatorning oʻzi qaysi biri ekanini ayta olmaydi.",
    outcomes: {
      succeeded: "Muvaffaqiyatli",
      failed: "Xatolik",
      orphaned: "buyurtmasiz",
    },
    fields: {
      attemptId: "urinish id",
      order: "buyurtma",
      created: "yaratilgan",
      result: "natija",
      errorCode: "xato kodi",
      errorMessage: "xato xabari",
      retryable: "qayta urinsa boʻladi",
      provider: "provayder",
      providerId: "provayderdagi id",
      language: "til",
      candidate: "nomzod",
      strategy: "strategiya",
      verified: "tasdiqlangan",
      matchConfidence: "moslik ishonchi",
      length: "uzunligi",
      cost: "narxi",
      latency: "kechikish",
    },
    detailAria: "Generatsiya urinishi",
    sequenceLine: "ketma-ketlik {sequence} · urinish {attempt}",
    detail: {
      identity: "Identifikatsiya",
      outcome: "Natija",
      vendor: "Provayder",
      nameVerification: "Ismni tekshirish",
      transcript: "Qoʻshiq matni",
      telemetry: "Telemetriya",
      close: "Yopish",
      verified: "Tasdiqlangan",
      noMatch: "Mos kelmadi",
      retryable: "Qayta urinish mumkin",
      notRetryable: "Qayta urinish mumkin emas",
    },
  },

  audit: {
    title: "Audit",
    paginationSubtitle:
      "{total} ta audit yozuvidan {start}–{end} koʻrsatilmoqda",
    subtitleAll: "Barcha amallar, avval yangilari — {note}.",
    subtitleFiltered: "Filtrlar boʻyicha amallar, avval yangilari — {note}.",
    subjects: {
      log: "Audit jurnali",
      verdict: "Zanjir boʻyicha xulosa",
    },
    noTotalNote:
      "bu endpoint qatorlarni sanamaydi, shuning uchun raqamlar sahifa doirasida",
    filtersAria: "Audit filtrlari",
    tableCaption: "Audit yozuvlari, eng yangisidan",
    recordCount: "yozuvlar: {count}",
    chips: {
      actor: "Kim",
      action: "Amal",
      outcome: "Natija",
      subjectType: "Obʻekt turi",
      subjectId: "Obʻekt id",
      recordedFrom: "Yozilgan (dan)",
      recordedThrough: "Yozilgan (gacha)",
    },
    hints: {
      actor:
        "UUID aktyor id bilan aniq mos keladi; qolgani foydalanuvchi nomi bilan aniq, katta-kichik harf farqlanmagan holda. Hech qachon prefiks ham, qism satr ham emas.",
      subjectType: "Bir vaqtda bitta tur — parametr skalyar.",
      subjectId:
        "Noaniq identifikator boʻyicha aniq moslik — UUID, Telegram id yoki konfiguratsiya versiyasi. Hech qachon ism emas.",
      action:
        "Nechta boʻlsa ham: takrorlar maydon ichida YOKI, maydonlar orasida VA.",
    },
    actorPlaceholder: "foydalanuvchi nomi yoki id",
    subtitles: {
      reading: "Jurnal oʻqilmoqda…",
      failed: "Jurnalni oʻqib boʻlmadi.",
    },
    range: {
      loadingNext: "Keyingi sahifa yuklanmoqda",
      loading: "Jurnal yuklanmoqda…",
      noneLoaded: "Sahifa yuklanmadi",
      noneOnPage: "Bu sahifada yozuvlar yoʻq",
      spanned: "yozuvlar: {count}, {first} dan {last} gacha",
      numbered: "{start}–{end}",
    },
    notes: {
      sessionEndedMessage:
        "Jurnalni oʻqishda davom etish uchun qayta kiring. Hech narsa yoʻqolmadi — bu oʻqish, u hech nima yozmadi.",
      stepUpMessage:
        "{message} Audit yoʻnalishlarining hech biri buni talab qilmaydi, demak bunga javob beradigan parol yoʻq. Bu — server tomonidagi nosozlik; quyidagi id bilan xabar bering.",
      forbiddenMessage:
        "Audit jurnalini faqat Owner va Admin oʻqiy oladi. Qatorlar bor — bu hisobga ularni koʻrishga ruxsat yoʻq va bu rad etishning oʻzi ham yozib qoʻyildi.",
      refusedFiltersMessage:
        "{message} Qayta soʻrash javobni oʻzgartirmaydi — u aytgan filtrni oling. Bu endpoint bermagan kursorni qoʻyish ham xuddi shunday rad etiladi.",
    },
    empty: {
      failedTitle: "Koʻrsatadigan narsa yoʻq",
      failedMessage:
        "Yuqoridagi oʻqish muvaffaqiyatsiz tugadi, shuning uchun jadval boʻsh — sababi filtrlarga bogʻliq emas.",
      noMatchTitle: "Bu filtrlarga mos yozuvlar yoʻq",
      noMatchMessage:
        "Har bir audit qilinadigan amal, rad etishlar ham, bu yerga qator yozadi. Oynani kengaytiring yoki filtrni oling — yuqoridagi chiplar qaysilari yoqilganini aytadi.",
      logEmptyTitle: "Jurnalda yozuvlar yoʻq",
      logEmptyMessage:
        "Hali hech narsa yozilmagan — kimdir kirgan tizimda bu mumkin emas, chunki kirishning oʻzi alohida qator yozadi.",
    },
    table: {
      recorded: "Qayd etilgan ({zone})",
      seq: "Ketma-ketlik raqami",
      actor: "Bajaruvchi",
      action: "Amal",
      outcome: "Natija",
      subject: "Obyekt",
      exposure: "Ochilgan maʼlumot hajmi",
      reason: "Sabab",
      correlation: "Korrelyatsiya",
    },
    outcome: {
      ok: "Muvaffaqiyatli",
      denied: "Ruxsat berilmadi",
      error: "Tizim xatoligi",
    },
    reasons: {
      reasonWithheld: "asosiy matn yashirilgan",
      noReasonText: "sabab matni qayd etilmagan",
    },
    verify: {
      title: "Audit jurnali butunligini tekshirish",
      description:
        "Maʼlumotlar oʻzgartirilganligini aniqlash uchun ketma-ket audit yozuvlari boʻyicha kriptografik HMAC xesh-zanjirini tekshiradi.",
      successTitle: "Audit jurnali butunligi tasdiqlandi",
      successMessage:
        "HMAC tamgʻalari zanjiri {count} ta tekshirilgan yozuvda uzilmagan.",
      failureTitle: "Butunlikni tekshirish muvaffaqiyatsiz: zanjir uzilgan!",
      failureMessage:
        "#{entryId} yozuvida HMAC imzosi mos kelmadi. Jurnal maʼlumotlari oʻzgartirilgan boʻlishi mumkin.",
      checkAgain: "Qayta tekshirish",
      checking: "Tekshirilmoqda…",
      checkedAt: "Tekshirilgan vaqt",
      rowsChecked: "Tekshirilgan qatorlar",
      lastSeq: "Oxirgi raqam",
      walk: "Aylanib chiqish",
      firstBreak: "Ilk uzilish",
      protection: "Himoya",
      validSentence: "Jurnal yozilgan paytidan beri oʻzgartirilmagan.",
      brokenSentence: "Jurnal buzilgan yoki maʼlumotlar soxtalashtirilgan.",
      partialSentence:
        "Tekshirilgan chegaragacha toʻgʻri; hamma qatorlar tekshirilmadi.",
    },
  },

  admins: {
    title: "Administratorlar",
    subtitle: "{active} ta kira oladi · {deactivated} ta kira olmaydi",
    subject: "Operatorlar roʻyxati",
    subtitles: {
      reading: "Roʻyxat oʻqilmoqda…",
      failed: "Roʻyxatni oʻqib boʻlmadi.",
      truncated:
        "{counted} — Server koʻpi bilan {cap} ta hisob qaytaradi va nimani tashlab ketganini aytmaydi, shuning uchun bu roʻyxat toʻliq boʻlmasligi mumkin.",
    },
    tableCaption:
      "Operator hisoblari — avval kira oladiganlar, keyin oʻchirilganlar",
    tooltips: {
      deactivated:
        "Hisob mavjud va kira olmaydi. U saqlanadi, chunki audit jurnali unga ishora qiladi.",
      temporaryCredential:
        "Bu hisobda hali ham boshqa odam tanlagan parol turibdi.",
    },
    roleHints: {
      owner:
        "Bu roʻyxatni oʻqiy oladigan yagona rol va hisob amallari kelganda ular ham shu rolda boʻladi.",
      admin:
        "Bloklash, blokdan chiqarish va kredit berish, ustiga Support qila oladigan hamma narsa. Bu roʻyxatni oʻqiy olmaydi.",
      support:
        "Yozuvlarni oʻqiydi va qoʻshimcha tasdiq bilan shaxsiy maʼlumotlarni ocha oladi. Bu roʻyxatni oʻqiy olmaydi.",
      viewer:
        "Faqat maskalangan yozuvlarni oʻqiydi — ochish ham, oʻzgartirish ham yoʻq. Bu roʻyxatni oʻqiy olmaydi.",
    },
    notes: {
      sessionEndedMessage: "{message} Qaytishning yagona yoʻli — qayta kirish.",
      stepUpTitle:
        "Server bu yoʻnalishda mavjud boʻlmagan qoʻshimcha tasdiqni soʻradi",
      stepUpMessage:
        "{message} Roʻyxatni oʻqish qayta tasdiqni talab qilmaydi (§6.8, 949-qator), demak bu — server tomonidagi ruxsat oʻzgarishi, bu yerda javob beriladigan narsa emas.",
      forbiddenMessage:
        "{message} {who} da admin.read katagi yoʻq, yaʼni hisoblar bor, lekin bu sessiya ularni roʻyxatlay olmaydi. Qayta soʻrash buni oʻzgartirmaydi va har bir urinish audit jurnalida rad etish sifatida qayd etiladi.",
      forbiddenRoleNamed: "{role} roli",
      forbiddenRoleUnknown: "Bu hisobning roli",
      staleMessage:
        "{message} Quyidagi hisoblar — oxirgi muvaffaqiyatli javob, joriysi emas.",
    },
    table: {
      username: "Foydalanuvchi nomi",
      role: "Rol",
      signIn: "Kirish",
      credential: "Hisob maʼlumoti",
      lastSignIn: "Oxirgi kirish",
      created: "Yaratilgan",
      attention: "Eʼtibor bering",
    },
    status: {
      active: "Faol",
      deactivated: "Oʻchirilgan",
      cannotSignIn: "kirish taqiqlangan",
    },
    credential: {
      temporary: "Vaqtinchalik",
      rotated: "Yangilangan",
    },
    lastLogin: {
      never: "Hech qachon",
      noSignInRecorded: "kirish qayd etilmagan",
    },
    roles: {
      owner: "Ega",
      admin: "Administrator",
      support: "Yordamchi",
      viewer: "Kuzatuvchi",
    },
    attentionTitle: "Eʼtibor talab qiladigan hisoblar",
    staleReasons: {
      neverSignedIn: "hech qachon kirmagan",
      temporaryPassword: "vaqtinchalik parol oʻzgartirilmagan",
      dormant: "{days} kundan beri kirmagan",
    },
    emptyTitle: "Administratorlar roʻyxati boʻsh",
    emptyMessage:
      "Ishga tushirilgan tizimda bunday boʻlishi mumkin emas — siz kirgan hisob roʻyxatda boʻlishi kerak edi. Ushbu panel toʻgʻri maʼlumotlar bazasiga ulanganligini tekshiring.",
    noWritesNote:
      "Operator yaratish — ushbu talqindagi yagona hisob yozuvi amali. Rolni oʻzgartirish, boshqaning parolini tiklash va hisobni oʻchirish hali qoʻllab-quvvatlanmaydi — ular uchun tugma faqat 404 qaytargan boʻlardi. CLI (bayram.admin.bootstrap) birinchi Egani yaratadi va faol Ega qolmaganda huquqni tiklaydi, oʻz parolingizni esa shu konsoldan oʻzgartirasiz.",
    forbiddenTitle: "Roʻyxat faqat Egaga koʻrinadi",
    create: {
      button: "Yangi operator",
      title: "Operator qoʻshish",
      description:
        "Hisob faol holda, siz kiritgan parol bilan yaratiladi. Egasi birinchi kirishda bu parolni almashtirishi shart — shungacha har bir yoʻnalish 403 qaytaradi — va butun amal siz koʻrsatgan sabab bilan audit jurnaliga yoziladi.",
      noun: "yangi hisobni",
      usernameLabel: "foydalanuvchi nomi (majburiy)",
      usernameHint:
        "{min} tadan {max} tagacha belgi: kichik lotin harflari, raqamlar, nuqta, pastki chiziq va defis; birinchi va oxirgi belgi harf yoki raqam boʻlsin. @ ishlatilmaydi — pochta koʻrinishidagi login faqat serverda yaratiladi, chunki qayta tasdiqlash subyekt sifatida nomning oʻzini ishlatadi.",
      usernameInvalid:
        "Bunday nom uchun qayta tasdiqlash mumkin emas. Faqat kichik lotin harflari, raqamlar, nuqta, pastki chiziq va defis; birinchi va oxirgi belgi harf yoki raqam boʻlsin.",
      passwordLabel: "vaqtinchalik parol (majburiy)",
      passwordHint:
        "Kamida {min} ta belgi. Uni alohida kanal orqali yetkazing — birinchi kirishda almashtiriladi va bu yerda boshqa koʻrsatilmaydi.",
      roleLabel: "rol (majburiy)",
      ownerNote:
        "Roʻyxatda «Ega» yoʻq: bazada faqat bitta faol Ega boʻladi, egalik esa serverda `python -m bayram.admin.bootstrap --reset-owner` buyrugʻi bilan topshiriladi.",
      submit: "{username} ni yaratish",
      submitFallback: "Operator yaratish",
      pending: "Yaratilmoqda…",
      stepUpNote:
        "{username} ni yaratish uchun shu nomga bogʻlangan tasdiq kerak.",
      createdTitle: "{username} yaratildi",
      createdMessage:
        "Parolni alohida kanal orqali yetkazing. {username} uni birinchi kirishda almashtirishi shart, shungacha har bir yoʻnalish 403 qaytaradi.",
    },
  },

  errors: {
    notFoundTitle: "Bunday sahifa mavjud emas.",
    backToDashboard: "Boshqaruv paneliga qaytish",
    detail: {
      sessionEndedTitle: "Sessiya tugadi",
      sessionEndedMessage:
        "Buni oʻqish uchun qayta kiring. Sessiya cookieʼsi va uning CSRF juftligi birga qoʻyiladi va birga oʻchiriladi, shuning uchun rad etilgan token sessiyaning oʻzi yoʻqligini bildiradi — qayta soʻrash uni qaytarmaydi.",
      misconfiguredTitle: "Bu joylashtirish notoʻgʻri sozlangan",
      misconfiguredMessage:
        "API soʻrov manzilini rad etdi. Bu — joylashtirish xatosi, sizning ishingiz emas va qayta urinish uni tuzatmaydi: BAYRAM_ADMIN_PUBLIC_ORIGIN bu panel beriladigan manzilga mos emas.",
      forbiddenTitle: "Rolingiz buni oʻqiy olmaydi: {noun}",
      roleCannotTitle: "Rolingiz buni qila olmaydi",
      needsReauthTitle: "Bu amal uchun qayta tasdiq kerak",
      notFoundTitle: "Bunga hech narsa saqlanmagan: {noun}",
      conflictTitle: "Buni sizdan oldin boshqa birov oʻzgartirdi",
      conflictMessage:
        "{message} Ekrandagi holat qayta oʻqildi; yana harakat qilishdan oldin uni tekshiring.",
      invalidTitle: "Soʻrov notoʻgʻri deb rad etildi",
      invalidMessage:
        "{message} Xuddi shu soʻrov xuddi shunday rad etiladi; takrorlamang, oʻzgartiring.",
      tooManyStepUpsTitle: "Qayta tasdiq urinishlari juda koʻp",
      tooManyStepUpsMessage:
        "{message} Bu hisoblagich sessiyaga bogʻlangan, shuning uchun bu ekranda kutish uni tozalamaydi — qayta kiring.",
      rateLimitedTitle: "Soʻrovlar cheklandi",
      budgetSpentTitle: "Ochish limitingiz tugadi",
      driftTitle: "Bu panel va server shartnoma boʻyicha kelishmaydi",
      driftMessage:
        "{message}{fields} Ikki yigʻilma mos kelmaguncha bu yerdagi hech narsaga ishonib boʻlmaydi; chetlab oʻtmang, xabar bering.",
      driftFields: " Maydonlar: {paths}.",
      offlineTitle: "API bilan bogʻlana olmadi: {noun}",
      dependencyTitle: "Bogʻliqlik javob bermayapti",
      failedTitle: "Yuklab boʻlmadi: {noun}",
      noCountdown: "{message} Konvertda orqaga sanoq boʻlmagan.",
      tryAgainIn: "{message} {seconds} soniyadan soʻng qayta urining.",
    },
    query: {
      noCorrelationId: "correlation id yoʻq",
      sessionEndedTitle: "Sessiya tugadi",
      originTitle: "Bu konsol API qabul qilmaydigan manzildan berilmoqda",
      originMessage:
        "{message} Bu — joylashtirish sozlamasi (BAYRAM_ADMIN_PUBLIC_ORIGIN), sizning xatoyingiz emas; qayta urinish uni oʻzgartirmaydi.",
      stepUpTitle:
        "{subject}: server bu yoʻnalishda mavjud boʻlmagan qoʻshimcha tasdiqni soʻradi",
      forbiddenTitle: "{subject} bu rolga koʻrinmaydi",
      driftTitle: "{subject}: bu yigʻilma serverning javobini tushunmaydi",
      driftMessage: "{message} ({paths})",
      refusedFiltersTitle: "{subject}: server bu filtrlarni rad etdi",
      rateLimitedTitle: "{subject}: API bu sessiya soʻrovlarini cheklamoqda",
      rateLimitedWait: " {seconds} soniyadan soʻng qayta urining.",
      staleTitle: "{subject} yangilanishdan toʻxtadi",
      staleMessage:
        "{message} Quyidagi qatorlar — oxirgi muvaffaqiyatli javob, joriysi emas.",
      offlineTitle: "{subject} API bilan bogʻlana olmadi",
      failedTitle: "{subject} yuklanmadi",
      notFoundTitle: "{subject}: bunday id bilan hech narsa yoʻq",
    },
    notFound: {
      title: "Bunday sahifa mavjud emas.",
      backToDashboard: "Boshqaruv paneliga qaytish",
    },
    routeError: {
      title:
        "Ushbu ekranni chiqarishda xatolik yuz berdi. Tafsilotlar brauzer konsolida.",
      reload: "Qayta yuklash",
    },
    emptyState: {
      defaultTitle: "Maʼlumotlar mavjud emas",
      defaultMessage: "Hozircha hech narsa yozilmagan.",
    },
    dialog: {
      defaultCancel: "Bekor qilish",
      defaultConfirm: "Tasdiqlash",
    },
  },

  reveal: {
    stepUpTitle: "Ushbu amal uchun qayta autentifikatsiyadan oʻting",
    stepUpExplanation:
      "Bu amal A+S (Autentifikatsiya + Qayta tekshirish) belgisi bilan belgilangan: shunchaki ruxsat yetarli emas, konsol aynan shu obyekt uchun yana parolingizni talab qiladi.",
    stepUpCostsNoBudgetNote:
      "Hech qanday toʻlov olinmadi va hech narsa ochilmadi: parol tekshiruvi limitdan oldin bajariladi, shuning uchun bekor qilingan qayta autentifikatsiya hech qanday yozuv sarflamaydi.",
    stepUpChangesNothingNote:
      "Hali hech narsa oʻzgarmadi: parol tekshiruvi yozishdan oldin bajariladi, shuning uchun rad etilgan autentifikatsiya hisobda hech narsani oʻzgartirmaydi va auditga faqat rad etish qayd etiladi.",
    revealIsAuditedNote:
      "Har bir maʼlumotni ochish amali sizning ismingiz, obyekt, ustunlar va sababni koʻrsatuvchi audit qatorini yozadi va u oʻqishdan oldin yoziladi — hatto oʻqish muvaffaqiyatsiz boʻlsa ham javobgarlik saqlanib qoladi. Qatorda QAYSI ustunlar ochilgani yoziladi, ulardagi matn emas.",
    roleRefusalNote:
      "Ushbu rad etish ruxsatnoma tekshiruvidan emas, yoʻnalishning oʻz himoyasidan keldi, shuning uchun qayta autentifikatsiya uni oʻzgartira olmaydi: sizning rolingiz bu qatorda huquqqa ega emas.",
    costRecords: "{count} ta yozuv",
    revealButton: "Ochish",
    revealFieldAria: "Ochish: {field}",
    revealedRecordsAria: "ochilgan yozuvlar",
    fields: {
      recipientNameDisplay: "qabul qiluvchining ismi, koʻrsatilganidek",
      recipientNameRaw: "qabul qiluvchining ismi, aynan terilganidek",
      recipientLookupKey: "qabul qiluvchini qidirish kaliti",
      recipientCandidates: "qabul qiluvchi ismi variantlari",
      note: "qabul qiluvchiga xat",
      approvedLyrics: "tasdiqlangan qoʻshiq matni",
      sttTranscript: "ovozli xabar yozuvlari",
      nameCandidateText: "ism variantlari, eshitilganidek",
      phone: "telefon raqami",
      firstName: "ism, Telegramdagidek",
      lastName: "familiya, Telegramdagidek",
      telegramUsername: "@foydalanuvchi nomi",
    },
    fieldHints: {
      recipientNameDisplay:
        "Quvur kuylagan ism. Boshqa hamma joyda birinchi belgigacha maskalangan.",
      recipientNameRaw:
        "Mijoz tergan belgilar — “qaysi apostrofni qoʻygan” degan savolga javob.",
      recipientLookupKey:
        "Ismlarni solishtiruvchi taqqoslagan yigʻilgan kalit.",
      recipientCandidates:
        "Koʻrib chiqilgan barcha yozilish variantlari va har birini bergan strategiya.",
      note: "Mijoz qabul qiluvchi haqida yozgan erkin matn. 30 kunlik soatda.",
      approvedLyrics: "Mijoz tasdiqlagan toʻliq qoʻshiq matni.",
      sttTranscript:
        "Nutqni matnga oʻgiruvchi nimani eshitgani, har dubl uchun bitta yozuv. Sahifalab, sahifasiga toʻlov.",
      nameCandidateText:
        "Har bir urinish taklif qilgan ism matni, har dubl uchun bitta yozuv. Sahifalab, sahifasiga toʻlov.",
      phone:
        "Telegramning “kontakt ulashish” tugmasi orqali bir marta yuborilgan E.164 raqami. Boshqa hamma joyda oxirgi raqamlargacha maskalangan. Hisob mavjud ekan saqlanadi; /forget uni oʻchiradi.",
      firstName:
        "Qabul qiluvchining emas — mijozning oʻz ismi, Telegram kontaktidan.",
      lastName: "Koʻpincha yoʻq: Telegram uni talab qilmaydi.",
      telegramUsername:
        "“@” siz. Mijoz oʻzi tanlagan va oʻzgartira oladigan taxallus; barqaror identifikator emas.",
    },
    actions: {
      reveal: "ushbu obyekt boʻyicha shaxsiy maʼlumotlarni ochish",
      orderForceDeliver:
        "ushbu buyurtmani majburiy yetkazildi holatiga oʻtkazish",
      userBlock: "ushbu mijozni bloklash yoki blokdan chiqarish",
      creditGrant: "ushbu hisobga kreditlar berish",
      moderationDecide: "ushbu moderatsiya holati boʻyicha qaror qabul qilish",
      userPurge: "ushbu mijozning maʼlumotlarini butunlay oʻchirish",
      configWrite: "sozlamalarni oʻzgartirish",
      orderEvidenceExport:
        "ushbu buyurtmaning dalillar toʻplamini eksport qilish",
      auditExport: "audit jurnalini eksport qilish",
      adminManage: "administrator hisoblarini boshqarish",
      broadcastSend:
        "bu xabarnomani yaratilishida qotirilgan auditoriyaga yuborish",
      commerceWrite: "narxlar, sotuv va xush kelibsiz sovgʻasini oʻzgartirish",
    },
    reasons: {
      customerRequest: "mijoz soʻradi",
      gdprErasure: "maʼlumotlarni oʻchirish soʻrovi",
      abuseReport: "qoidabuzarlik haqida xabar",
      supportInvestigation: "qoʻllab-quvvatlash xizmati tekshiruvi",
      incident: "hodisa",
      bakeOff: "strategiyalarni solishtirish",
      routineOps: "rejali amallar",
      other: "boshqa — quyida sababini koʻrsating",
    },
    dialog: {
      title: "Ochish: {subjectType} {subjectLabel}",
      reasonRequired:
        "Sabab kodini tanlang. U majburiy, audit qatoriga tushadi va usiz server ochishni rad etadi.",
      confirm: "Ochish — {cost}",
      pending: "Ochilmoqda…",
      nextPage: "Keyingi sahifa — yangi ochish, yana {cost}",
      budgetSpentTitle: "Sizning limitingiz ({scope}) tugadi.",
      recordsUnknown: "Server bu ochish nechta yozuv soʻraganini aytmadi.",
      recordsAsked: "Bu ochish {count} ta yozuv soʻradi.",
      recordsLeft: " Shu soatda qolgan yozuvlar: {count}.",
      conversationsLeft: " Bugunga qolgan suhbatlar: {count}.",
      noCountdown: "Konvertda orqaga sanoq boʻlmagan.",
      windowResets:
        "Bu oyna {delay} dan keyin yangilanadi. Oyna qatʼiy, siljiydigan emas.",
      nothingCharged:
        "Hech narsa hisobdan chiqarilmadi va hech narsa oshkor qilinmadi — rad etilgan ochish oʻz narxini qaytaradi.",
      roleRefused: "Rolingiz buni qila olmaydi.",
      refused: "Ochish rad etildi.",
      stepUpPendingTitle: "Yana bir qadam: parolni qayta kiriting.",
      stepUpNote:
        "Siz bu {subjectType} da {cost} maskasini olishni soʻradingiz.",
      stepUpAsk:
        "{subjectType} {subjectLabel} uchun {cost} ni ochish aynan shu obʻektga berilgan ruxsatni talab qiladi. Hech narsa hisobdan chiqarilmadi.",
      budgetNotMeasured:
        "Limit: bu sessiyada hali oʻlchanmagan. Server har ochishda qolganini bildiradi.",
      budgetRecords: "shu soatda qolgan yozuvlar: {count}",
      budgetConversations: "bugunga qolgan suhbatlar: {count}",
      pageSize: "{count} ta yozuv",
      pageSizeLabel: "bu sahifa qaytarishi mumkin boʻlgan yozuvlar soni",
      mixedShape: "Bu ustunlarni bitta ochishda birlashtirib boʻlmaydi.",
      nothingToShow: "Koʻrsatadigan narsa yoʻq.",
      reasonCodeLabel: "sabab kodi (majburiy)",
      reasonRefLabel: "tiket havolasi (ixtiyoriy)",
      reasonTextLabel: "nima uchun (ixtiyoriy, {max} belgi, 90 kun saqlanadi)",
      ceilingsSeparate:
        " Ikki chegara alohida: birini sarflash ikkinchisini sarflamaydi.",
      recordsNotTouched: "yozuvlar: oxirgi ochish ularga tegmadi",
      conversationsNotTouched: "suhbatlar: tegilmagan",
      pageSizeNote:
        "Bu — hisobdan chiqarish, mavjud narsaning chegarasi emas: limit oʻqishdan oldin yechiladi, shuning uchun toʻliq boʻlmagan sahifa ham soʻralgan narxni oladi.",
      refMalformed:
        "Faqat harflar, raqamlar, #, _ va -, 64 belgigacha. Boshqasini server rad etadi — rad etilgan tana esa audit qatorini yozmaydi, bu §9.2 amalini notoʻgʻri uzish yoʻli.",
      refCredentialShaped:
        "Harf, raqam, _ va - dan iborat 40 va undan ortiq belgi audit chegarasiga hisob maʼlumoti boʻlib koʻrinadi va ochish hisobdan chiqarilishidan oldin rad etiladi. Qisqartiring yoki # yoki boshqa ajratgich qoʻshing.",
      scopeRecords: "soatlik yozuvlar limiti",
      scopeUnknown: "ochish",
      scopeConversations: "kunlik suhbatlar limiti",
      costRecordsOne: "{count} ta yozuv",
      costRecordsMany: "{count} ta yozuv",
      costConversationsOne: "{count} ta suhbat",
      costConversationsMany: "{count} ta suhbat",
      costAnd: "{records} va {conversations}",
      retrySeconds: "{count} s",
      retryMinutes: "{count} daq",
      returnedRecords:
        "{charged} ta hisoblangan yozuvdan {returned} tasi qaytarildi. ",
      chargeIsThePage:
        "Hisob — bu ochish qaytarishga huquqli boʻlgan sahifa uchun, topilgani uchun emas.",
    },
    shapes: {
      single: "bitta yozuv",
      paged: "yozuvlarning bitta sahifasi",
    },
    stepUpDialog: {
      submit: "Tasdiqlash",
      pending: "Tasdiqlanmoqda…",
      passwordLabel: "Parolingiz",
      zeroGrace:
        "Bu amal uchun ruxsat berilgan zahoti tugaydi: u aynan shu bitta soʻrovni vakolatlaydi.",
      graceWindow:
        "Ruxsat bir martalik emas. Server belgilagan qisqa oyna ichida u qayta urinishga ham, sahifalangan ochishning keyingi sahifasiga ham yoʻl beradi — qancha oshkor boʻlishini ruxsat emas, limit cheklaydi.",
      wrongPassword: "Bu parol qabul qilinmadi.",
      refused: "Qayta tasdiq rad etildi.",
      rateLimited:
        "Qayta tasdiq limiti tugadi. U sessiyaga bogʻlangan, shuning uchun qayta kirish yangi oyna boshlaydi — bu yerda kutish yordam bermaydi.",
      invalidScope:
        "Server bu obʻekt id sini qamrov sifatida saqlay olmadi. Bu — id qanday qurilgani boʻyicha panel xatosi, qayta terib oʻtib boʻladigan narsa emas.",
    },
    dateRange: {
      recorded: "Yozilgan",
      recordedFrom: "Yozilgan (dan)",
      recordedTo: "Yozilgan (gacha)",
      created: "Yaratilgan",
      createdFrom: "Yaratilgan (dan)",
      createdTo: "Yaratilgan (gacha)",
      halfOpenHint:
        "Yarim ochiq: “dan” kiradi, “gacha” kirmaydi. Vaqt {zone} da.",
      bothEndsHint:
        "Ikkala uchi ham kiradi, bu API dagi boshqa hamma roʻyxatlardan farqli. Vaqt {zone} da.",
    },
    stepUp: {
      title: "Ushbu amal uchun qayta autentifikatsiyadan oʻting",
    },
  },
  broadcasts: {
    title: "Xabarnomalar",
    stats: {
      campaigns: "Xabarnomalar",
      inFlight: "Yuborilmoqda",
      recipients: "Yozilgan qabul qiluvchilar",
      lastSend: "Oxirgi yuborish",
      noSendYet: "Hali biror yuborish boshlanmagan",
    },
    subject: "Xabarnomalar roʻyxati",
    subjectOne: "Bu xabarnoma",
    subjectRecipients: "Qabul qiluvchilar jurnali",
    tableCaption:
      "Xabarnomalar, eng yangi tuzilganidan boshlab — har bir xabarnomaga bitta qator, qabul qiluvchiga emas",
    filtersAria: "Xabarnoma filtrlari",
    newCampaign: "Yangi xabarnoma",
    newCampaignAria: "Yangi xabarnoma — xabar tuzish va auditoriyani muzlatish",
    atLeast: "kamida {count}",
    subtitles: {
      reading: "Xabarnomalar oʻqilmoqda…",
      failed: "Xabarnomalarni oʻqib boʻlmadi.",
      onThisPage: "Bu sahifada: {count}.",
      campaigns: "Xabarnomalar: {total}.",
      campaignsFiltered: "Bu filtrlarga mos xabarnomalar: {total}.",
    },
    range: {
      loading: "Birinchi sahifa yuklanmoqda…",
      loadingNext: "Keyingi sahifa yuklanmoqda…",
      noneLoaded: "Hech qanday sahifa yuklanmadi.",
      none: "Hozircha xabarnomalar yoʻq.",
      noneMatching: "Bu filtrlarga birorta xabarnoma mos kelmadi.",
      numbered: "{start}–{end}{total}",
      onThisPage: "Bu sahifada: {count}{total}",
      ofTotal: " / {total}",
    },
    filter: {
      state: "Holat",
      stateHint:
        "Bir vaqtda bir nechtasi — bu YOKI: parametr takrorlanadi va API shunday oʻqiydi.",
      kind: "Turi",
      kindHint:
        "Tur xabarnoma tuzilganda eʻlon qilinadi va matnni tahrirlash uni oʻzgartirmaydi.",
    },
    chips: {
      state: "Holat",
      kind: "Turi",
      join: " yoki ",
    },
    table: {
      title: "Xabarnoma",
      kind: "Turi",
      state: "Holat",
      audience: "Auditoriya",
      progress: "Yetkazish",
      createdBy: "Tuzgan",
      created: "Tuzilgan",
      noCreator: "hisob oʻchirilgan",
      scheduledFor: "{at} ga rejalashtirilgan",
    },
    empty: {
      title: "Hozircha xabarnomalar yoʻq",
      message:
        "Bu oʻrnatmada hali hech narsa tuzilmagan. Xabarnoma auditoriyadan boshlanadi — uni maʻlumotnomada yigʻing yoki shu yerda ustani oching.",
      filteredTitle: "Bu filtrlarga birorta xabarnoma mos kelmadi",
      filteredMessage:
        "Filtrlar faqat holat va tur boʻyicha toraytiradi; boshqa holatdagi xabarnoma hech qayerga ketmagan.",
    },
    notes: {
      forbiddenMessage:
        "Rolingiz /api/broadcasts ni oʻqiy olmaydi. Xabarnomalar bor — bu hisobga ularni roʻyxatlashga ruxsat yoʻq.",
      sessionEndedMessage:
        "{message} Sessiya cookieʻsi yoʻqolgan, shuning uchun qaytishning yagona yoʻli — qayta kirish.",
      refusedFiltersMessage:
        "{message} Qayta soʻrash javobni oʻzgartirmaydi — u aytgan filtrni tozalang yoki toraytiring.",
      notFoundMessage:
        "Bu identifikator boʻyicha xabarnoma saqlanmagan. Rad javobi identifikatorni qaytarmaydi, shuning uchun oʻtgan havolangizni tekshiring.",
    },
    state: {
      draft: "Qoralama",
      expanding: "Auditoriya yigʻilmoqda",
      ready: "Yuborishga tayyor",
      sending: "Yuborilmoqda",
      paused: "Toʻxtatib turilgan",
      completed: "Yakunlangan",
      cancelled: "Bekor qilingan",
      failed: "Nosozlik",
    },
    stateHint: {
      draft:
        "Tuzilgan, lekin auditoriya hali yoyilmagan. API bu holatda hech nima qaytarmaydi: qabul qiluvchi qatorlari xabarnoma yaratilishi bilan yozila boshlaydi.",
      expanding:
        "Qabul qiluvchi qatorlari hali yozilmoqda. Ular toʻliq boʻlmaguncha yuborishni tasdiqlab boʻlmaydi — yarim yozilgan jurnal yarim auditoriya demakdir.",
      ready:
        "Auditoriya yozilgan, hech narsa yuborilmagan. Yuborishni faqat shu holatdan tasdiqlash mumkin.",
      sending:
        "Xabarlar hozir ketmoqda. Hisoblagichlar bu ekranga tegmasdan ham oʻsadi.",
      paused:
        "Boʻlaklar orasida toʻxtatilgan. Ishchi allaqachon olgan qatorlar yana bir necha soniya yakuniga yetadi, shuning uchun hisoblagichlar harakatda qoladi.",
      completed:
        "Har bir qabul qiluvchi qatori yakunga yetdi. Telegram rad etgan xabarlar yashirilmaydi, sanaladi — xabarnoma baribir yakunlangan.",
      cancelled:
        "Butunlay toʻxtatilgan. Ketib boʻlgani ketgan; hisoblagichlar nolga tushirilmagan.",
      failed:
        "Yurishning oʻzi nosoz tugadi — sababi xato kodida. Ayrim rad javoblari xabarnomani bunday baholamaydi.",
    },
    kind: {
      service: "Xizmat",
      marketing: "Marketing",
    },
    kindHint: {
      service:
        "Mahsulot mijozga aytishi shart boʻlgan xabar — uzilish, narx oʻzgarishi. Marketing roziligini qaytarib olganlardan tashqari auditoriya tanlagan hammaga boradi.",
      marketing:
        "Mahsulot yubormoqchi boʻlgan xabar — aksiya, eʻlon. Faqat marketing roziligini berganlarga boradi.",
    },
    recipientState: {
      pending: "Navbatda",
      sending: "Yuborilmoqda",
      sent: "Yetkazildi",
      failed: "Xato",
      skippedBlocked: "Oʻtkazib yuborildi — bloklangan",
      undeliverable: "Yetkazib boʻlmaydi",
      unknown: "Natija nomaʻlum",
    },
    progress: {
      settledOf: "{total} tadan {settled} tasi yakunlandi",
      notStarted: "Hali hech narsa yuborilmadi",
    },
    audience: {
      size: "{count} ta hisob",
      frozenAt: "{at} da muzlatilgan",
      frozenNote:
        "Auditoriya xabarnoma tuzilganda belgilangan va boshqa oʻzgarmaydi. Keyin qoʻshilganlar unga kirmagan, ketganlar esa hamon ichida.",
      written: "{size} tadan {written} ta qabul qiluvchi qatori yozildi",
      incomplete:
        "Auditoriya hali yozilmoqda, shuning uchun bu sonlar yakuniy emas.",
      everyone:
        "Bu auditoriyada birorta qoida yoʻq: bu HAR BIR hisob, boʻsh tanlov emas.",
      unreadable:
        "Bu yigʻilma saqlangan filtrni oʻqiy olmaydi. Yozilganda u qonuniy edi, keyingi sxema versiyasi esa uni tushunmaydi; xabarnomaning taqdiri allaqachon hal boʻlgan.",
      missing: "Bu xabarnoma bilan birga filtr hujjati saqlanmagan.",
      chipsLabel: "Muzlatilgan auditoriya",
    },
    detail: {
      backToList: "Barcha xabarnomalar",
      loading: "Xabarnoma oʻqilmoqda…",
      headingAudience: "Auditoriya",
      captionAudience:
        "Xabarnoma kimga qaratilgani va bu qachon hal qilingani. Faqat oʻqish uchun: xabarni kim eshitishini oʻzgartirish — bu yangi xabarnoma.",
      headingMessage: "Xabar",
      captionMessage:
        "Qabul qiluvchi koʻradigan narsa — Telegramga ketadigan matnning oʻzi: har bir tilga bitta matn va hech qanday shaxsiylashtirishsiz.",
      headingDelivery: "Yetkazish",
      captionDelivery:
        "Bitta voronkaning ikkita hisobi: ishchining jamlanmasi va oʻsha sonlarning qabul qiluvchi qatorlari boʻyicha qayta sanogʻi. Yuborish paytida ular farq qiladi — bu xato emas, halol manzara.",
      headingRecipients: "Qabul qiluvchilar",
      captionRecipients:
        "Har bir hisobga bitta qator, niqoblangan holda. Rad javoblarini topish uchun natija boʻyicha filtrlang.",
      headingRecord: "Yozuv",
      rolledUp: "Ishchi jamlanmasi",
      recounted: "Qatorlar boʻyicha qayta sanoq",
      counters: {
        audience: "Auditoriya",
        written: "Yozilgan qatorlar",
        unsettled: "Yakunlanmagan",
        sent: "Yetkazildi",
        failed: "Xatolar",
        skipped: "Oʻtkazib yuborildi",
        undeliverable: "Yetkazib boʻlmaydi",
        unknown: "Nomaʻlum",
        settled: "Yakunlangan",
      },
      countersHint: {
        audience:
          "Segment tuzilish paytida qancha sanagan boʻlsa, oʻsha. Boshqa oʻzgarmaydi.",
        written: "Yoyilish hozirgacha nechta qabul qiluvchi qatorini yozgani.",
        unsettled:
          "Natijasi yoʻq qatorlar — navbatda yoki aynan hozir ishchi tomonidan olingan.",
        sent: "Telegram qabul qilgan xabarlar.",
        failed: "Telegram rad etgan xabarlar, sababi kod sifatida yozilgan.",
        skipped:
          "Har ikki tomondagi bloklash tufayli oʻtkazib yuborilgan hisoblar.",
        undeliverable: "Telegram chat endi mavjud emasligini aytmoqda.",
        unknown:
          "Toʻxtatilgan vazifa bu qatorlarni olingan holda qoldirgan va ular hech qachon qayta urinilmaydi. Xabar yetib borgan boʻlishi ham mumkin — bu xato emas va hech qachon xato deb sanalmaydi.",
        settled:
          "Beshta yakuniy natijaning yigʻindisi. Bu beshtasi auditoriyaga teng boʻlishi shart emas.",
      },
      facts: {
        createdBy: "Tuzgan",
        createdAt: "Tuzilgan",
        scheduledFor: "Rejalashtirilgan vaqt",
        scheduledBy: "Tasdiqlagan",
        startedAt: "Boshlangan",
        finishedAt: "Tugagan",
        reasonCode: "Sabab",
        reasonRef: "Tiket",
        errorCode: "Xato kodi",
        segmentHash: "Auditoriya barmoq izi",
        unknownActor: "hisob oʻchirilgan",
        notScheduled: "rejalashtirilmagan",
        notStarted: "boshlanmagan",
        notFinished: "tugamagan",
        noReason: "yozilmagan",
        noError: "yoʻq",
      },
      body: {
        language: "Til",
        asSent: "Qabul qiluvchi koʻradigan holda",
        renderedLength: "Telegram hisobida {limit} belgidan {length} tasi",
        overLimit:
          "Telegram bunday xabar uchun qabul qiladigan chegaradan koʻp.",
        image: "Rasm biriktirilgan",
        imageCached:
          "bir marta yuklangan — keyingi yuborish yuklashga tushmaydi",
        imageNotCached:
          "hali yuklanmagan — yuklash uchun birinchi qabul qiluvchi kutadi",
        noImage: "Rasmsiz",
        video: "Video biriktirilgan",
        videoCached:
          "bir marta yuklangan — keyingi yuborish yuklashga tushmaydi",
        videoNotCached:
          "hali yuklanmagan — sinov nusxasini joʻnating va bu yerda «yuklangan» deb yozilganini tekshiring",
        button: "Tugma: {label} → {url}",
        noButton: "Tugmasiz",
        none: "Bu xabarnomada xabar matni yoʻq.",
      },
      recipients: {
        tableCaption: "Bu xabarnomaning qabul qiluvchilari, niqoblangan holda",
        filterState: "Natija",
        filterStateHint:
          "Bir vaqtda bir nechtasi — bu YOKI. “Nomaʻlum” alohida natija va hech qachon xatolarga qoʻshilmaydi.",
        columnRecipient: "Qabul qiluvchi",
        columnLanguage: "Til",
        columnState: "Natija",
        columnAttempts: "Urinish",
        columnError: "Xato kodi",
        columnSettled: "Yakunlandi",
        erased: "soʻrov boʻyicha oʻchirilgan",
        notSettled: "yakunlanmagan",
        noError: "—",
        emptyTitle: "Hozircha qabul qiluvchi qatorlari yoʻq",
        emptyMessage:
          "Auditoriya hali yozilmoqda yoki bu xabarnoma hech kimni tanlamagan.",
        emptyFilteredTitle: "Bu filtrga birorta qabul qiluvchi mos kelmadi",
        emptyFilteredMessage:
          "Boshqa natijada qatorlar boʻlishi mumkin — koʻrish uchun filtrni oling.",
        noIdColumnNote:
          "Bu yerda hech bir rol uchun Telegram ID ustuni yoʻq va uni beradigan ochish ham yoʻq.",
      },
    },
    actions: {
      send: "Yuborish",
      sendAria:
        "Yuborish — xabarnomani muzlatilgan auditoriyaga ketishga tasdiqlash",
      pause: "Toʻxtatib turish",
      resume: "Davom ettirish",
      cancel: "Xabarnomani bekor qilish",
      readOnly: "Rolingiz xabarnomalarni oʻqiy oladi, lekin yubora olmaydi.",
    },
    sendDialog: {
      title: "Bu xabarnomani tasdiqlash",
      description:
        "Bu — xabarlar ketishiga olib keladigan amal. U auditda ismingiz, koʻrsatgan sababingiz va auditoriya hajmi bilan qayd etiladi.",
      countWarning: "Bu xabarni {count} kishi oladi.",
      frozenNote:
        "Oʻsha auditoriya {at} da muzlatilgan va hozir qayta sanalmaydi. Keyin qoʻshilganlarning hech biri unga kirmagan.",
      whenLabel: "Qachon",
      whenNow: "Hozir yuborish",
      whenLater: "Keyinga rejalashtirish",
      atLabel: "Yuborish vaqti",
      atHint:
        "Oʻz vaqt mintaqangizda. Xabarnomani bu ekran emas, navbat kuzatuvchisi oladi.",
      atInPast:
        "Bu vaqt allaqachon oʻtgan. Kechroq vaqt tanlang yoki hozir yuboring.",
      atMissing: "Yuborish vaqtini tanlang.",
      confirmNow: "Hozir {count} kishiga yuborish",
      confirmLater: "{count} kishi uchun rejalashtirish",
      pending: "Tasdiqlanmoqda…",
      stepUpNote:
        "Yuborish uchun aynan shu xabarnoma doirasida parolingiz yana kerak. Hali hech narsa ketmadi: parol tekshiruvi yozuvdan oldin boʻladi.",
      noRecipients:
        "Bu xabarnomada qabul qiluvchi qatorlari yoʻq, yuborishga hech kim yoʻq.",
    },
    pauseDialog: {
      title: "Xabarnomani toʻxtatib turish",
      description:
        "Yetkazish bir necha soniyada toʻxtaydi. Ishchi allaqachon olgan qatorlar tashlab yuborilmaydi, yakuniga yetkaziladi, shuning uchun hisoblagichlar yana bir oz oʻsadi — bu pauzaning ishlashi, nosozligi emas.",
      confirm: "Yetkazishni toʻxtatish",
      pending: "Toʻxtatilmoqda…",
    },
    resumeDialog: {
      title: "Xabarnomani davom ettirish",
      description:
        "Yetkazish toʻxtagan joyidan davom etadi. Auditoriya oʻzgarmaydi — u tuzilish paytida muzlatilgan — va hech kimga xabar ikki marta bormaydi.",
      confirm: "Yetkazishni davom ettirish",
      pending: "Davom ettirilmoqda…",
    },
    cancelDialog: {
      title: "Xabarnomani bekor qilish",
      description:
        "Xabarnoma butunlay toʻxtaydi va uni qayta ishga tushirib boʻlmaydi. Qaytadan tuzish — bu yangidan muzlatilgan auditoriyali yangi xabarnoma.",
      noRecall:
        "Bu hech narsani qaytarib olmaydi: {count} ta xabar allaqachon yetkazilgan va yetkazilganicha qoladi. Hisoblagichlar nolga tushirilmaydi.",
      confirm: "Xabarnomani bekor qilish",
      pending: "Bekor qilinmoqda…",
    },
    conflict: {
      title: "Xabarnoma allaqachon boshqa holatga oʻtgan",
      message:
        "Hozir u: {state}, shuning uchun bu amal endi qoʻllanilmaydi. Ekranda joriy holat bor — qayta urinishdan oldin uni oʻqing.",
    },
    wizard: {
      title: "Yangi xabarnoma",
      subtitle:
        "Kim eshitishini tanlang, matnni yozing va hech narsa joʻnatilmasdan oldin uni qayta oʻqing.",
      subject: "Bu xabarnoma",
      stepsAria: "Xabarnoma bosqichlari",
      stepOf: "{index} / {total} · {name}",
      back: "Orqaga",
      next: "Keyingisi: {name}",
      readOnlyTitle: "Xabarnoma tuzish uchun xabarnoma huquqi kerak",
      readOnlyMessage:
        "Sizning rolingiz xabarnomalarni va ularning yetkazilishini koʻra oladi, lekin tuza va joʻnata olmaydi. Administratordan joʻnatishni yoki rolingizni kengaytirishni soʻrang.",
      createdNote:
        "Xabarnoma yaratildi va uning auditoriyasi muzlatildi: {count} ta akkaunt. Hozircha hech narsa joʻnatilmadi.",
      createdLink: "Xabarnomani ochish",
      steps: {
        audience: "Auditoriya",
        message: "Xabar",
        review: "Tekshirish va joʻnatish",
      },
      audience: {
        heading: "Buni kim oladi",
        caption:
          "Auditoriyani server eʼlon qiladigan maydonlardan yigʻing. Pastdagi son aniq — joʻnatishga ruxsat aynan shu songa beriladi.",
        builderLabel: "Xabarnoma auditoriyasi",
        frozenLocked:
          "Bu auditoriya muzlatilgan: qabul qiluvchilar qatorlari allaqachon yozilgan, filtr esa kim tanlanganining yozuviga aylandi. Boshqa odamlarga yozish — bu yangi xabarnoma.",
        everyoneWarning:
          "Qoida yoʻq: bu HAR BIR akkaunt, boʻsh tanlov emas. Butun bazani nazarda tutmagan boʻlsangiz, qoida qoʻshing.",
        registryFailedTitle: "Auditoriya maydonlarini oʻqib boʻlmadi",
        registryForbidden:
          "Sizning rolingiz auditoriya lugʻatini oʻqiy olmaydi, shuning uchun konstruktor koʻrsatilmaydi.",
        refusalCounting:
          "Auditoriya sanalmoqda… son kelgach, keyingi bosqich ochiladi.",
        refusalInvalid:
          "Auditoriyada server rad etadigan qoida bor. Davom etishdan oldin yuqorida belgilangan qoidani tuzating.",
        refusalNobody:
          "Bu auditoriyada xabar yetkaziladigan odam yoʻq, demak yozadigan matn ham yoʻq. Uni kengaytiring yoki kim bloklanganini tekshiring.",
        refusalUnreadable:
          "Auditoriya maydonlari mavjud emas, shuning uchun bu auditoriyani tekshirib boʻlmaydi.",
        counting: "Sanalmoqda…",
        countForbidden: "Sizning rolingiz auditoriyani sanay olmaydi.",
        countFailed: "Auditoriyani sanab boʻlmadi: {message}",
        reachable: "Xabarni {count} kishi oladi",
        matched:
          "{matched} filtrga mos · {blocked} biz tomonimizdan bloklangan · {botBlocked} botni bloklagan. Oxirgi ikkisi kesishadi; auditoriya — birinchi son.",
        byLanguage: "Tillar boʻyicha: {split}",
        sampleShow: "Bir nechta akkauntni koʻrsatish",
        sampleHide: "Namunani yashirish",
        sampleCaption:
          "Bu auditoriyadan {count} ta akkaunt — maʼlumotnomadagi kabi niqoblangan holda.",
        sampleAccount: "Akkaunt",
        sampleLanguage: "Til",
        sampleJoined: "Birinchi aloqa",
        sampleEmpty:
          "Bu filtrga hech kim mos kelmadi, koʻrsatadigan narsa yoʻq.",
        sampleFailed: "Namunani oʻqib boʻlmadi: {message}",
        sampleNote:
          "Bu auditoriyaning oʻzi emas, aql bovar qiladimi degan tekshiruv: hammasini {limit} tadan varaqlash uchun maʼlumotnomani shu filtr bilan oching.",
      },
      message: {
        heading: "Unda nima yozilgan",
        caption:
          "Sarlavha bizniki — xabarnomani shu orqali topamiz. Xabar esa mijoz oʻqiydigan matn.",
        titleLabel: "Xabarnoma sarlavhasi",
        titleHint:
          "Ichki — qabul qiluvchiga hech qachon bormaydi. {limit} belgigacha.",
        titleMissing: "Xabarnomaga sarlavha kerak.",
        kindLabel: "Turi",
        bodiesHeading: "Xabar",
        bodiesCaption:
          "Auditoriya oʻqiydigan har bir til uchun bitta xabar. Unda hech kim oʻqimaydigan til taklif qilinmaydi; oʻqiladigan tilni esa tashlab ketib boʻlmaydi.",
        noLanguages:
          "Bu auditoriyada hali tillar yoʻq, demak yozadigan narsa ham yoʻq. Orqaga qaytib, sanoqni tekshiring.",
        languagesAria: "Bu auditoriyadagi tillar",
        languageReady: "tayyor",
        languageMissing: "yozilmagan",
        bodyLabel: "{language} tilidagi xabar",
        counter:
          "{limit} belgidan {sent} tasi — Telegram sanaganidek ({typed} terildi).",
        markupHint:
          "Faqat Telegram belgilari: {tags}. Har bir teg yopilishi shart, havolaga esa toʻliq http(s) manzil kerak.",
        imageLabel: "Rasm (ixtiyoriy)",
        imageHint:
          "Bu tizim allaqachon saqlagan faylning kaliti. Rasm biriktirilsa, chegara 1 024 belgigacha tushadi.",
        videoLabel: "Video (ixtiyoriy)",
        videoHint:
          "Operator broadcast_media vositasi bilan yuklagan .mp4 faylning kaliti. 50 MB gacha; chegara 1 024 belgigacha tushadi.",
        videoExclusiveHint:
          "Xabarda rasm yoki video boʻladi, ikkalasi emas. Bu maydonni toʻldirish uchun boshqasini tozalang.",
        buttonLabelLabel: "Tugma yozuvi (ixtiyoriy)",
        buttonHint:
          "Tugmaga ham yozuv, ham havola kerak — yo ikkalasi, yo hech biri.",
        buttonUrlLabel: "Tugma havolasi (ixtiyoriy)",
        buttonUrlHint: "Ommaviy xostli toʻliq http(s) manzil.",
        previewHeading: "Qabul qiluvchi koʻrgani kabi",
        previewCaption:
          "Uzunlik oʻlchanadigan aynan oʻsha tahlildan chiziladi: bu yerda yoʻq narsa joʻnatmada ham boʻlmaydi.",
        previewAria: "{language} tilidagi xabar koʻrinishi",
        previewEmpty: "Hali hech narsa yozilmagan.",
        previewImage: "Rasm biriktirilgan: {key}",
        previewVideo: "Video biriktirilgan: {key}",
        previewSpoiler: "Qabul qiluvchi Telegramda bosmaguncha yashirin.",
        previewUnparsed:
          "Quyidagi belgilash tuzatilmaguncha koʻrinishni chizib boʻlmaydi.",
        incomplete: "Hali yozilishi kerak: {languages}.",
        issues: {
          empty: "Bu til uchun xabar hali yozilmagan.",
          blankText: "Belgilash olib tashlansa, xabarda soʻz qolmaydi.",
          incompleteTag: "Tegning yopuvchi «>» belgisi yoʻq.",
          unknownTag: "Bu Telegram qabul qilmaydigan HTML teg.",
          badAttribute:
            "Tegda ruxsat etilmagan atribut bor. href faqat havolada boʻlishi mumkin.",
          selfClosing:
            "Oʻzini yopadigan teg Telegram belgilashi emas — juftini yozing.",
          unbalanced: "Teg yopilmagan yoki ochilmagan tegni yopmoqda.",
          nestedLink: "Havola ichida boshqa havola boʻlmaydi.",
          notMarkup: "Matnda izoh yoki eʼlon bor — bu belgilash emas.",
          badHref: "Havola manzili toʻliq http(s) URL boʻlishi kerak.",
          tooLong:
            "{actual} ta belgi, Telegram esa {limit} tasini qabul qiladi. Ampersand va teglar joʻnatmada maydondagidan qimmatroq turadi.",
          badUrl:
            "Tugma havolasi ommaviy xostli toʻliq http(s) URL boʻlishi kerak.",
          buttonPair:
            "Tugmaga ham yozuv, ham havola kerak — yo ikkalasi, yo hech biri.",
          badStorageKey: "Bu tizim yozgan saqlash kaliti emas.",
          bothMedia: "Xabarda rasm yoki video boʻladi, ikkalasi emas.",
          badVideoKey:
            "Video kaliti .mp4 bilan tugaydigan saqlash kaliti boʻlishi kerak.",
        },
        testSend: {
          action: "Sinov nusxasini joʻnatish",
          actionAria:
            "Sinov nusxasini joʻnatish — bu xabarni roʻyxatdagi bitta akkauntga yetkazish",
          title: "Sinov nusxasini joʻnatish",
          description:
            "Tuzilgan xabar bitta akkauntga joʻnatiladi, toki uni Telegramda oʻqish mumkin boʻlsin. Bu audit jurnaliga yoziladi.",
          freezeWarning:
            "Sinov joʻnatish uchun xabarnoma mavjud boʻlishi kerak, shuning uchun tasdiqlash auditoriyani hozir MUZLATADI. Keyingi bosqichda joʻnatishni tasdiqlamaguningizcha, oʻsha auditoriyaga hech narsa bormaydi.",
          allowlistNote:
            "Uni faqat shu tizimning sinov qabul qiluvchilari roʻyxatidagi akkauntlar olishi mumkin; bu roʻyxat — sozlama, huquq emas.",
          recipientLabel: "Sinov qabul qiluvchining Telegram id raqami",
          recipientHint:
            "Faqat raqamlar. Akkaunt sinov roʻyxatida boʻlishi shart.",
          confirm: "Sinov nusxasini joʻnatish",
          pending: "Joʻnatilmoqda…",
          sent: "{recipient} ga joʻnatildi. Xabarnomani tasdiqlashdan oldin Telegramda oʻqing.",
          refusedTitle: "Sinov joʻnatish rad etildi",
          refusedMessage:
            "Qabul qiluvchi bu tizimning sinov roʻyxatida yoʻq. Roʻyxat boʻsh holda yetkaziladi va admin muhitida beriladi — uni boshqaradigan odamdan akkauntni qoʻshishni soʻrang.",
          subject: "Sinov joʻnatish",
        },
      },
      review: {
        audienceHeading: "Auditoriya",
        audienceCaption: "Joʻnatishga ruxsat beriladigan son.",
        audienceCount: "Xabarni {count} kishi oladi",
        audienceFrozenCount:
          "Yozilgan va kutayotgan qabul qiluvchi qatorlari: {count}",
        freezeWarning:
          "Joʻnatish avval auditoriyani muzlatadi: qabul qiluvchilar oʻsha lahzada aniqlanadi va boshqa qayta sanalmaydi. Keyin qoʻshilgan odam unga kirmaydi, ketgan odam esa unda qoladi.",
        audienceRulesAria: "Muzlatiladigan auditoriya",
        messageHeading: "Xabar",
        messageCaption: "Har bir til aynan nimani olishi.",
        sendHeading: "Joʻnatish",
        sendCaption:
          "Bu — xabarlarni chiqaradigan amal. U sizning ismingiz, sababingiz va auditoriya hajmi bilan yoziladi.",
        confirmLabel: "Auditoriyani tasdiqlash uchun {count} deb yozing",
        confirmHint:
          "Xabarlar chiqishidan oldingi oxirgi tekshiruv: yuqoridagi sonni tering.",
        confirmMismatch: "Bu auditoriya hajmi emas. {count} deb yozing.",
        submitNow: "Auditoriyani muzlatib, {count} kishiga hozir joʻnatish",
        submitLater:
          "Auditoriyani muzlatib, {count} kishi uchun rejalashtirish",
        pending: "Joʻnatilmoqda…",
        stepUpNote:
          "Joʻnatish uchun parolingiz yana kerak — aynan shu xabarnoma doirasida. Hozircha hech narsa chiqmadi: parol tekshiruvi yozuvdan oldin oʻtadi.",
        driftTitle: "Auditoriya sanalganidan beri oʻzgardi",
        driftMessage:
          "Sizga {expected} ta akkaunt koʻrsatilgandi; hozir filtr {actual} tasini tanlaydi. Hech narsa yaratilmadi.",
        driftReview: "Orqaga qaytib, auditoriyani qayta oʻqish",
        driftInsist: "Hozirgi holicha muzlatish ({count})",
      },
    },
  },
  segments: {
    title: "Kengaytirilgan segment",
    description:
      "Auditoriyani server eʼlon qilgan maydonlardan yigʻing. Bu yerda ism ham, telefon raqami ham, xabar matni ham yoʻq — faqat akkaunt haqidagi faktlar.",
    builderLabel: "Segment qoidalari",
    everyone: "Hozircha qoida yoʻq — hamma tanlangan.",
    everyoneWarning:
      "Boʻsh segment toraytirilgan segment emas: unga bazadagi har bir akkaunt tushadi.",
    frozenNote:
      "Auditoriya xabarnoma yaratilganda muzlatiladi. Keyin segmentni tahrirlash allaqachon rejalashtirilgan yuborishga taʼsir qilmaydi.",
    readOnlyNote: "Bu auditoriya muzlatilgan va endi tahrirlanmaydi.",
    summary: "{rules} / {maxRules} qoida · ichma-ichlik {depth} / {maxDepth}",
    addRule: "Qoida qoʻshish",
    addGroup: "Guruh qoʻshish",
    removeRule: "Bu qoidani oʻchirish",
    removeGroup: "Bu guruhni oʻchirish",
    clearAll: "Segmentni tozalash",
    fieldLabel: "Maydon",
    conditionLabel: "Shart",
    valueLabel: "Qiymat",
    chooseField: "Maydonni tanlang…",
    unknownField: "{key} — endi taklif qilinmaydi",
    unavailableField: "{capability} jadvali kerak, bu oʻrnatmada esa u yoʻq.",
    unavailableOption: "{label} — bu yerda mavjud emas",
    aggregateField:
      "Boshqa jadvallar boʻyicha hisoblanadi, shuning uchun bu qoida qimmatroq.",
    groupLabel: "«{mode}» sharti bilan guruh",
    ruleLabel: "{index}-qoida",
    depthLimitReached: "Ichma-ichlik server chegarasiga ({maxDepth}) yetdi.",
    ruleLimitReached:
      "Segmentda allaqachon {maxRules} ta qoida bor — bu server chegarasi.",
    matchLabel: "Ular qanday birlashadi",
    loading: "Maydonlar reyestri oʻqilmoqda…",
    loadFailed:
      "Maydonlar reyestrini oʻqib boʻlmadi, shuning uchun qoida tuzib boʻlmaydi.",
    forbidden:
      "Rolingizda xabarnoma huquqi yoʻq, shuning uchun maydonlar reyestri yopiq.",
    match: {
      all: "Barchasi",
      any: "Istalgani",
      none: "Hech biri",
    },
    heading: {
      all: "BARCHA shartga mos akkauntlar:",
      any: "KAMIDA BITTA shartga mos akkauntlar:",
      none: "HECH BIR shartga mos kelmaydigan akkauntlar:",
    },
    ops: {
      eq: "teng",
      neq: "teng emas",
      in: "shulardan biri",
      not_in: "shulardan hech biri emas",
      gt: "dan koʻp",
      gte: "dan kam emas",
      lt: "dan kam",
      lte: "dan koʻp emas",
      between: "oraligʻida",
      is_true: "ha",
      is_false: "yoʻq",
      is_null: "hech qachon boʻlmagan",
      is_not_null: "boʻlgan",
      within_last_days: "soʻnggi N kun ichida",
      not_within_last_days: "soʻnggi N kun ichida emas",
      within_next_days: "keyingi N kun ichida",
    },
    opsInstant: {
      gt: "keyin",
      gte: "shu kundan boshlab",
      lt: "gacha",
      lte: "shu kungacha, shu kun ham",
      is_null: "hech qachon boʻlmagan",
      is_not_null: "boʻlgan",
    },
    opHints: {
      between:
        "Yarim ochiq oraliq: birinchi chegara kiradi, ikkinchisi kirmaydi.",
      not_within_last_days:
        "Maydon boʻsh boʻlishi mumkin boʻlgan joyda bu hech qachon sodir boʻlmagan akkauntlarni ham oʻz ichiga oladi.",
      within_next_days:
        "Hozirgi paytdan oldinga sanaladi va hech qachon oʻtmishga qaramaydi.",
      in: "Bitta maydon ichidagi bir nechta qiymat YOKI deb oʻqiladi.",
    },
    value: {
      number: "Son",
      numberFrom: "Dan",
      numberTo: "Gacha (kirmaydi)",
      date: "Sana",
      dateFrom: "Dan",
      dateTo: "Gacha (kirmaydi)",
      wholeMonth: "Butun oy",
      wholeMonthHint:
        "Ikkala chegarani sizning vaqt mintaqangizdagi shu oy bilan toʻldiradi.",
      days: "Kun",
      daysPreset: "{days} kun",
      daysRange: "{min} dan {max} kungacha.",
      none: "Bu shart qiymat talab qilmaydi.",
      members: "Qiymatlar",
      memberPlaceholder: "Qiymat qoʻshing",
      addMember: "Qoʻshish",
      removeMember: "{value} ni oʻchirish",
      memberCount: "{count} / {max} qiymat",
      empty: "Kamida bitta qiymat tanlang.",
    },
    sort: {
      label: "Natijalar tartibi",
      key: "Saralash",
      direction: "Yoʻnalish",
      asc: "Avval eng kichigi",
      desc: "Avval eng kattasi",
      registryDefault: "Standart tartib (birinchi aloqa, avval yangilari)",
      narrowsNothing:
        "Saralash auditoriyani tartiblaydi, lekin hech qachon toraytirmaydi. Buning uchun qoida qoʻshing.",
      aggregateCost:
        "Bu saralash boshqa jadvallar boʻyicha hisoblanadi, shuning uchun yonida aniq jami rad etiladi.",
      nullsSortLow:
        "Bu hodisa boʻlmagan akkauntlar nol yoki epoxa boshi sifatida saralanadi.",
    },
    issues: {
      heading: "Segmentdan foydalanishdan oldin shularni tuzating",
      maxRules:
        "{actual} ta qoida, server esa koʻpi bilan {limit} tasini qabul qiladi.",
      maxDepth:
        "Ichma-ichlik {actual}, server esa koʻpi bilan {limit} ni qabul qiladi.",
      maxValueMembers:
        "«{field}» maydonida {actual} ta qiymat, server esa koʻpi bilan {limit} tasini qabul qiladi.",
      maxAggregateRules:
        "{actual} ta qoida boshqa jadvallar boʻyicha hisoblanadi, server esa koʻpi bilan {limit} tasini qabul qiladi.",
      emptyGroup: "Ichki guruhda kamida bitta qoida boʻlishi shart.",
      missingValue: "«{field}» maydoniga qiymat kerak.",
      unknownField: "«{field}» — bunday maydonni server eʼlon qilmaydi.",
      unavailableField: "«{field}» maydoniga bu oʻrnatmada yoʻq jadval kerak.",
      unsupportedOp: "«{field}» maydoni bu shartni qabul qilmaydi.",
      betweenIncomplete:
        "«{field}» maydoniga oraliqning ikkala chegarasi kerak.",
      betweenOrder: "«{field}» maydonida oraliq boshlanishidan oldin tugaydi.",
      daysOutOfRange:
        "«{field}» maydonida kunlar soni {min} dan {max} gacha boʻlishi kerak.",
      unsortableKey: "«{field}» maydoni boʻyicha saralab boʻlmaydi.",
      versionMismatch:
        "Bu panel {expected}-versiya hujjatlarini yozadi, server esa {actual}-versiyani soʻradi. Auditoriya yigʻishdan oldin sahifani qayta yuklang.",
    },
    chips: {
      label: "Segment qoidalari",
      rule: "{value} {op}",
      separatorAnd: "va",
      separatorOr: "yoki",
      separatorNone: "na",
    },
    fields: {
      telegram_user_id: "Telegram id",
      ui_language: "Bot tili",
      is_blocked: "Biz tomonidan bloklangan",
      bot_blocked: "Botni bloklagan",
      bot_blocked_at: "Botni bloklagan vaqti",
      joined_at: "Birinchi aloqa",
      last_activity_at: "Soʻnggi faollik",
      is_reachable: "Yuborish mumkin",
      has_profile: "Profili bor",
      has_phone: "Telefoni bor",
      has_username: "Username bor",
      has_avatar: "Avatari bor",
      onboarded_at: "Tanishuvni tugatgan",
      phone_shared_at: "Telefonini ulashgan",
      language_chosen_at: "Til tanlagan",
      has_credit_account: "Kredit hisobi bor",
      credit_balance: "Kredit balansi",
      lifetime_credits_granted: "Butun davr uchun berilgan kreditlar",
      first_metered_at: "Birinchi hisoblash",
      order_count: "Buyurtmalar",
      paid_order_count: "Toʻlangan buyurtmalar",
      delivered_order_count: "Yetkazilgan qoʻshiqlar",
      failed_order_count: "Muvaffaqiyatsiz buyurtmalar",
      first_order_at: "Birinchi buyurtma",
      last_order_at: "Soʻnggi buyurtma",
      last_delivered_at: "Soʻnggi yetkazish",
      order_state: "Buyurtma holati",
      plan_status: "Obuna holati",
      plan_ends_at: "Obuna tugaydi",
      plan_purchase_count: "Sotib olingan obunalar",
      topup_count: "Toʻldirishlar",
      topup_spend_minor: "Toʻldirish summasi, minor birlikda",
      last_topup_at: "Soʻnggi toʻldirish",
      has_paid_ever: "Hech boʻlmasa bir marta toʻlagan",
      has_abandoned_checkout: "Toʻlovni tashlab ketgan",
      bot_block_event_count: "Botni necha marta bloklagan",
      has_returned_after_block: "Blokdan keyin qaytgan",
      inbound_message_count: "U yuborgan xabarlar",
      last_inbound_message_at: "U yuborgan soʻnggi xabar",
      wizard_step: "Sehrgar qadami",
    },
    members: {
      ui_language: {
        uz_latn: "Oʻzbekcha (lotin)",
        uz_cyrl: "Oʻzbekcha (kirill)",
        ru: "Ruscha",
        en: "Inglizcha",
      },
      order_state: {
        draft: "Qoralama",
        brief_ready: "Brif tayyor",
        lyrics_ready: "Matn tayyor",
        authorized: "Toʻlov tasdiqlangan",
        generating: "Yaratilmoqda",
        delivered: "Yetkazilgan",
        failed: "Xato",
        cancelled: "Bekor qilingan",
      },
      plan_status: {
        none: "Hech qachon obuna sotib olmagan",
        active: "Obuna amalda, qoʻshiqlar qolgan",
        exhausted: "Obuna amalda, qoʻshiqlar tugagan",
        lapsed: "Obuna tugagan va qayta sotib olinmagan",
      },
    },
  },
  billing: {
    title: "Toʻlov kanali",
    stats: {
      intents: "Ochilgan toʻlovlar",
      settled: "Yakunlangan",
      faults: "Xato kiruvchi chaqiruvlar",
      attention: "Aralashuv kerak",
      ofPayments: "{count} ta toʻlov",
      period: {
        label: "Davr",
        day: "Kun",
        week: "Hafta",
        month: "Oy",
        year: "Yil",
      },
    },
    range: {
      onPage: "Bu sahifada {count} ta",
      onPageOf: "{total} tadan {count} ta",
    },
    subject: "Kanal",
    subjectPayments: "Toʻlovlar",
    subjectPayment: "Bu toʻlov",
    subjectCalls: "Kiruvchi chaqiruvlar",
    attention: {
      awaitingStale: "Kanal taymautidan uzoqroq ushlab turilgan",
      paidUnnotified: "Toʻlangan, ammo xabar berilmagan",
      paidNoReceipt: "Toʻlangan, sotuv yozilmagan",
    },
    lookup: {
      label: "Havola yoki Payme tranzaksiya identifikatori",
      placeholder: "a1b2c3d4e5f60718293a4b5c",
      submit: "Topish",
      malformed:
        "Bu havola emas. Toʻlov havolasi ham, Payme tranzaksiya identifikatori ham aniq 24 ta oʻn oltilik belgidan iborat.",
      noMatch: "Bu oʻrnatmada bunday havolali toʻlov yoʻq.",
      matchedRef: "Bizning toʻlov havolamizga mos keldi.",
      matchedTransaction:
        "Payme’ning oʻz tranzaksiya identifikatoriga mos keldi.",
    },
    intents: {
      title: "Toʻlovlar",
      caption: "Toʻlovlar",
      columns: {
        opened: "Ochilgan",
        reference: "Havola",
        state: "Holat",
        product: "Mahsulot",
        amount: "Summa",
        buyer: "Xaridor",
        rail: "Kanal",
        settled: "Yakunlangan",
        chain: "Zanjir",
      },
      buyerErased: "xaridor oʻchirilgan",
      settledByRail: "Payme orqali",
      settledByOperator: "qoʻlda",
      notSettled: "yakunlanmagan",
      railNever: "ochilmagan",
      railTransactions: "{count} × {state}",
      chainReceipt: "sotuv",
      chainGrant: "kredit",
      chainNotified: "xabar berilgan",
      chainNone: "hali hech narsa",
      sandboxBadge: "sinov",
      planShape: "{songs} qoʻshiq · {days} kun",
      emptyVirgin: "Bu yerda hech qachon toʻlov ochilmagan",
      emptyFiltered: "Bu filtrlarga mos toʻlov yoʻq",
      emptyFailed: "Toʻlovlar roʻyxati yuklanmadi",
      chips: {
        state: "Holat",
        product: "Mahsulot",
        settledBy: "Kim yakunlagan",
        attention: "Eʼtibor talab qiladi",
        sandbox: "Sinov muhiti",
        openedFrom: "Ochilgan sanadan",
        openedThrough: "Ochilgan sanagacha",
      },
    },
    lifeline: {
      title: "Bu pulga nima boʻldi",
      steps: {
        opened: "Toʻlov ochildi",
        railTransaction: "Payme tranzaksiya ochdi",
        performed: "Payme pulni yechdi",
        receipt: "Sotuv yozildi",
        creditGranted: "Kredit berildi",
        customerTold: "Mijozga xabar berildi",
      },
      status: {
        done: "bajarildi",
        pending: "hali emas",
        notApplicable: "tegishli emas",
        missing: "yoʻq",
      },
      notes: {
        neverOpened:
          "Payme bu toʻlov boʻyicha hech qachon tranzaksiya ochmagan. Qoʻlda yopilgan toʻlov ham xuddi shunday koʻrinadi.",
        awaitingRail:
          "Tranzaksiya ochiq va kanal hali javob bermadi. Bizning soatimiz bilan Payme’niki bir soat emas, shuning uchun bu kechikish emas, kutish.",
        buyerErased:
          "Xaridor oʻzini oʻchirishni soʻradi. Pul oʻtdi, lekin kredit beradigan ham, xabar beradigan ham qolmadi — bu holat, nomuvofiqlik emas.",
        planGrantsNothing:
          "Tarif qoʻshiqlarni ishlatilgani sari beradi, shuning uchun xarid paytida kredit bermaydi.",
        nameVideoGrantsNothing:
          "Yangi yil videosi toʻgʻridan-toʻgʻri toʻlanadi, shuning uchun qoʻshiq krediti berilmaydi.",
        notSettled:
          "Bu toʻlov yakunlanmagan, shuning uchun undan keyingi hech narsa boʻlishi ham kerak emas edi.",
        alreadyTold: "Tasdiq yuborilgan.",
        purged:
          "Buni qayd etgan qator saqlash muddati boʻyicha oʻchirilgan. Voqea boʻlgan; dalil muddati oʻtib oʻchirilgan.",
      },
    },
    dossier: {
      title: "Toʻlov {reference}",
      back: "Barcha toʻlovlar",
      notFound: "Bunday identifikatorli toʻlov yoʻq",
      notFoundMessage:
        "Bu oʻrnatmada bunday identifikatorli toʻlov yoʻq. Doskadagi qidiruv maydonida havolani tekshiring.",
      intentPanel: "Toʻlov",
      transactionsPanel: "Payme tranzaksiyalari",
      receiptPanel: "Sotuv",
      ledgerPanel: "Kredit jurnali",
      callsPanel: "Payme’ning shu toʻlov boʻyicha chaqiruvlari",
      chainStopPanel: "U qoʻshiqqa aylandimi?",
      transactionsNone:
        "Payme bu toʻlov boʻyicha hech qachon tranzaksiya ochmagan.",
      receiptNone: "Bu toʻlov boʻyicha sotuv yozilmagan.",
      ledgerNone: "Bu toʻlov boʻyicha hech qanday kredit harakati yozilmagan.",
      callsNever: "Payme bu toʻlov haqida bizga hech qachon murojaat qilmagan.",
      callsPurged:
        "Bu toʻlov kiruvchi jurnal saqlanadigan 90 kundan eski, shuning uchun uning chaqiruvlari muddati boʻyicha oʻchirilgan. Oʻchirilgan, yoʻq boʻlgan emas.",
      chainStopSingle:
        "Tizim tuzilishiga koʻra javob yoʻq. Kredit balansi — partiyalarsiz bitta son, shuning uchun hech bir soʻrov sotib olingan kredit qaysi qoʻshiqqa ketganini isbotlay olmaydi.",
      chainStopNameVideo:
        "Bu qoʻshiq emas, Yangi yil videosi: toʻlov shu videoni boshlaydi, video tayyorlanmasa esa xaridorning keyingi videosi uchun kredit sifatida saqlanadi.",
      chainStopPlan:
        "Tarif boʻyicha {included} tadan {used} ta qoʻshiq ishlatilgan.",
      chainStopPlanUnknown:
        "Tarif xaridi yozuvi topilmadi, shuning uchun qoʻshiqlarni hisoblab turgan qator ham yoʻq.",
      settleByHand: "Qoʻlda yopish",
      settleByHandCaveat:
        "Konsol buni bajarmaydi va taklif ham qilmaydi. Buyruq terminalda va faqat shu havola boʻyicha yechim Payme kabinetida tasdiqlangach ishga tushiriladi — bu jarayonga esa oʻsha kabinetni koʻrish taqiqlangan.",
      copyCommand: "Buyruqni nusxalash",
      copied: "Nusxalandi",
      fields: {
        reference: "Havola",
        state: "Holat",
        product: "Mahsulot",
        amount: "Summa",
        buyer: "Xaridor",
        merchant: "Kassa",
        opened: "Ochilgan",
        validUntil: "Amal qiladi",
        settled: "Yakunlangan",
        notified: "Tasdiq yuborilgan",
        settleNote: "Kim yakunlagan",
        cancelReason: "Bekor qilish sababi",
        performTime: "Oʻtkazilgan",
        createTime: "Yaratilgan",
        cancelTime: "Bekor qilingan",
        paymeTime: "Payme soati",
        source: "Qayerga yozilgan",
        provider: "Provayder",
        cabinetReference: "Kabinetdagi havola",
        creditsGranted: "Berilgan kreditlar",
        songsIncluded: "Tarifdagi qoʻshiqlar",
        songsUsed: "Ishlatilgan qoʻshiqlar",
        planEndsAt: "Tarif tugaydi",
        kind: "Turi",
        delta: "Oʻzgarish",
        reason: "Sabab",
        actor: "Kim yozgan",
      },
    },
    notify: {
      action: "Tasdiqni qayta yuborish",
      pending: "Navbatga qoʻyilyapti…",
      confirmTitle: "Tasdiq qayta yuborilsinmi?",
      confirmBody:
        "Mijoz oʻzi allaqachon qilgan toʻlov haqida xabar oladi. Hech narsa yechilmaydi, kredit berilmaydi va pul qatori yozilmaydi. Ikki marta bosilsa ham bitta xabar ketadi.",
      confirmLabel: "Tasdiqni yuborish",
      refusalNotPaid: "Bu toʻlov yakunlanmagan, tasdiqlaydigan narsa yoʻq.",
      refusalBuyerErased:
        "Xaridor oʻzini oʻchirishni soʻradi. Yuboradigan odam yoʻq; sotuv va kredit tegilmagan.",
      refusalAlreadyNotified:
        "Tasdiq allaqachon yuborilgan. Vazifa shu belgida toʻxtaydi, shuning uchun qayta yuborish hech narsa bermaydi.",
      sent: "Navbatga qoʻyildi. Vorker bir daqiqa ichida yuboradi.",
      replayed:
        "Allaqachon navbatda — bu bosish hech narsani oʻzgartirmadi, shundayligi ham kerak.",
      reasonLabel: "Nega qayta yuborilyapti",
      reasonHint:
        "Audit qatoriga sizning nomingiz bilan tushadi. Sizning soʻzlaringiz, mijozniki emas.",
      notDelivered:
        "Bu yerda biz yuborganimiz qayd etiladi. Mijoz koʻrdimi — bu Telegram tomonidagi fakt, bu bazada u yoʻq.",
    },
    pause: {
      pauseAction: "Toʻlovlarni toʻxtatish",
      resumeAction: "Toʻlovlarni tiklash",
      pauseTitle: "Yangi toʻlovlar toʻxtatilsinmi?",
      pauseBody:
        "Bot yangi toʻlov havolalarini berishni toʻxtatadi. Jarayondagi toʻlovlarga taʼsir qilmaydi va pul hech qayerga koʻchmaydi. Har qanday operator buni bir bosishda qaytaradi.",
      pauseLabel: "Toʻlovlarni toʻxtatish",
      pausePending: "Toʻxtatilyapti…",
      resumeTitle: "Toʻlovlar tiklansinmi?",
      resumeBody:
        "Bot yana toʻlov havolalarini bera boshlaydi. Toʻxtatilgan vaqtdagi hech narsa qayta bajarilmaydi.",
      resumeLabel: "Toʻlovlarni tiklash",
      resumePending: "Tiklanyapti…",
      reasonLabel: "Nega kalit oʻzgartirilyapti",
      reasonHint:
        "Audit qatoriga sizning nomingiz bilan tushadi. Bitta qator yetarli.",
    },
    rails: {
      heading: "Toʻlov kanallari",
      names: { rhmt: "Rahmat", payme: "Payme", checkoutuz: "checkout.uz" },
      on: "Yoqilgan",
      off: "Oʻchirilgan",
      notWired: "Env’da ulanmagan",
      notWiredHint:
        "Bot muhiti oxirgi ishga tushishda bu kanalni ulamagan, shuning uchun kanal ulanmaguncha kalit hech narsaga taʼsir qilmaydi.",
      wiredUnknownHint:
        "Bot muhitida qaysi kanallar ulanganini xabar qilmagan, shuning uchun faqat kalit koʻrsatilgan.",
      turnOn: "Yoqish",
      turnOff: "Oʻchirish",
      turnOnAria: "{rail}’ni yoqish",
      turnOffAria: "{rail}’ni oʻchirish",
      offTitle: "{rail} orqali sotuv toʻxtatilsinmi?",
      offBody:
        "Bot {rail} tugmalarini koʻrsatmaydi va yangi {rail} toʻlovlarini rad etadi. Boshlangan toʻlovlar baribir oʻtkaziladi va hisobga yoziladi. Boshqa kanallarga taʼsir qilmaydi.",
      offLabel: "{rail}’ni oʻchirish",
      offPending: "Oʻchirilyapti…",
      onTitle: "{rail} orqali sotuv qayta yoqilsinmi?",
      onBody:
        "Agar kanal muhitda ulangan boʻlsa va toʻlovlar toʻxtatilmagan boʻlsa, bot {rail}’ni yana taklif qiladi.",
      onLabel: "{rail}’ni yoqish",
      onPending: "Yoqilyapti…",
      reasonLabel: "Nega kanal kaliti oʻzgartirilyapti",
      reasonHint: "Audit qatoriga sizning nomingiz bilan tushadi. Bitta qator yetarli.",
      failedTitle: "Oʻzgartirib boʻlmadi",
      loadFailed: "Toʻlov kanallarini oʻqib boʻlmadi",
    },
    calls: {
      title: "Kiruvchi chaqiruvlar",
      subtitle:
        "Payme bu oʻrnatmaga qilgan har bir JSON-RPC chaqiruvi, yangilari birinchi.",
      caption: "Payme’dan kiruvchi chaqiruvlar",
      columns: {
        at: "Qachon",
        method: "Metod",
        replyCode: "Javob",
        reference: "Havola",
        transactionId: "Payme tranzaksiyasi",
        duration: "Davom etdi",
        peerIp: "Tugun",
      },
      peerIpNote: "Payme’ning maʼlumot markazi, mijoz emas.",
      faultsOnly: "Faqat xatolar",
      allCalls: "Barcha chaqiruvlar",
      empty: "Payme bu manzilga hech qachon murojaat qilmagan",
      emptyMessage:
        "Ishlayotgan kanalda qoʻlda yopilgan toʻlov ham xuddi shunday koʻrinadi, shuning uchun bu hech qachon «shlyuz ishlamayapti» degani emas.",
      emptyFiltered: "Bu filtrlarga mos chaqiruv yoʻq",
      emptyFilteredMessage:
        "Bu oʻrnatmada chaqiruvlar bor, lekin biri ham siz soʻragan oraliq yoki turga tushmaydi.",
      emptyFailed: "Jurnal yuklanmadi",
      emptyFailedMessage:
        "Yuqoridagi izohda serverning javobi va keltirish uchun korrelyatsiya identifikatori bor.",
      chips: {
        method: "Metod",
        faultsOnly: "Faqat xatolar",
        reference: "Havola",
        transactionId: "Payme tranzaksiyasi",
        from: "Sanadan",
        through: "Sanagacha",
      },
    },
  },
  support: {
    title: "Qoʻllab-quvvatlash",
    subject: "murojaatlar navbati",
    subjectOne: "bu murojaat",
    subjectBoard: "qoʻllab-quvvatlash doskasi",
    atLeast: "kamida {count}",
    refresh: "Yangilash",
    backToBoard: "Doskaga qaytish",
    openTicket: "Murojaatni ochish",
    tableCaption: "Qoʻllab-quvvatlash murojaatlari, avval yangilari",
    filtersAria: "Murojaat filtrlari",
    subtitles: {
      reading: "Navbat oʻqilmoqda…",
      failed: "Navbatni oʻqib boʻlmadi",
      onThisPage: "shu sahifada {count} ta",
      tickets: "{count} ta murojaat",
      ticketsFiltered: "filtrlarga {count} ta murojaat mos keldi",
    },
    range: {
      onPage: "shu sahifada {count} ta",
      onPageOf: "{total} tadan {count} tasi",
      none: "Hozircha murojaat yoʻq",
      noneMatching: "Filtrlarga birorta murojaat mos kelmadi",
    },
    board: {
      aria: "Qoʻllab-quvvatlash doskasi, toʻrtta ustun",
      columnAria: "{status}, {count} ta murojaat",
      cardAria: "{customer} yuborgan {reference} murojaati, {status}",
      columnCount: "bu ustunda {count} ta",
      empty: "Bu ustun boʻsh",
      emptyFiltered: "Bu yerda filtrlarga hech narsa mos kelmadi",
      loading: "Doska oʻqilmoqda…",
      undescribedHidden:
        "Tavsiflanmagan murojaatlar doskada koʻrinmaydi — odam tugmani bosgan, ammo hech nima yozmagan. Bu yozuvlar saqlanadi va ularni roʻyxatdan topasiz.",
      dropHere: "«{status}» ustuniga koʻchirish",
      cannotDropHere: "«{from}» dagi murojaatni «{to}» ga koʻchirib boʻlmaydi",
    },
    status: {
      new: "Yangi",
      inProgress: "Ishda",
      waiting: "Mijoz javobi kutilmoqda",
      resolved: "Hal qilindi",
    },
    statusHint: {
      new: "Bunga hali hech kim qaramagan. Bu ustunga hech narsa qaytmaydi.",
      inProgress: "Murojaat kimningdir qoʻlida, mijoz esa bizni kutmoqda.",
      waiting:
        "Biz mijozga savol berdik, javob undan. U yozmaguncha bu yerda hech nima siljimaydi.",
      resolved:
        "Javob berilgan va yopilgan. Mijozning javobi uni yana «Ishda» ustuniga ochadi, yopilgan sana esa saqlanadi.",
    },
    source: {
      deliveryButton: "Tayyor qoʻshiq",
      supportCommand: "/support",
    },
    sourceHint: {
      deliveryButton:
        "Tayyor qoʻshiq ostidagi tugma orqali ochilgan, shuning uchun buyurtma maʼlum.",
      supportCommand:
        "Botning istalgan joyida yozilgan, shuning uchun buyurtma yoʻq. Navbat esa oʻsha-oʻsha.",
    },
    card: {
      reference: "Raqam",
      customer: "Mijoz",
      order: "Buyurtma",
      noOrder: "Buyurtmasiz",
      opened: "Ochilgan",
      updated: "Oxirgi oʻzgarish",
      assignee: "Kimda",
      unassigned: "Hech kimda",
      events: "{count} ta yozuv",
      language: "Qaysi tilda",
      body: "Bizga nima yozdilar",
      noBody: "Tavsif qoldirilmagan",
      noBodyHint:
        "Mijoz murojaatni ochgan va hech nima yozmagan. Yozuv saqlanadi: qancha odam bizga aytmoqchi boʻlib, keyin voz kechganini faqat shu koʻrsatadi.",
      inGroup: "Qoʻllab-quvvatlash guruhiga yuborilgan",
      notInGroup: "Qoʻllab-quvvatlash guruhida yoʻq",
      notInGroupHint:
        "Kartochka hali yuborilmagan yoki bu stendda qoʻllab-quvvatlash guruhi sozlanmagan. Murojaat yoʻqolmagan va mijozda uning raqami bor.",
      resolvedAt: "Yopilgan",
      reopened: "Qayta ochilgan",
      reopenedHint:
        "Bu murojaat bir marta yopilgan va qaytib keldi. Yopilgan sana ataylab saqlanadi.",
    },
    actions: {
      move: "Koʻchirish",
      moveTo: "«{status}» ustuniga koʻchirish",
      claim: "Oʻzimga olaman",
      assign: "Topshirish",
      reply: "Mijozga javob berish",
      note: "Ichki eslatma qoʻshish",
      reopen: "Qayta ochish",
      resolve: "Hal qilindi",
      pickColumn: "Ustunni tanlang",
      readOnly:
        "Rolingiz murojaatlarni oʻqishga ruxsat beradi, javob berishga emas.",
      cancel: "Bekor qilish",
    },
    dialogs: {
      assign: {
        title: "Murojaatni operatorga topshirish",
        label: "Operator nomi",
        placeholder: "dilnoza",
        hint: "Operatorlar roʻyxati tekshirilmaydi: nom qanday boʻlsa shunday yoziladi, toki ishdan ketgan operator navbat tarixini oʻzi bilan olib ketmasin.",
        submit: "Topshirish",
        pending: "Topshirilmoqda…",
        invalid:
          "Faqat kichik lotin harflari, raqamlar, nuqta, chiziqcha va pastki chiziq.",
      },
      reply: {
        title: "Mijozga javob berish",
        label: "Javobingiz",
        placeholder:
          "Murojaat qaysi tilda ochilgan boʻlsa, oʻsha tilda yozing.",
        hint: "Mijozga botda, u bizga yozgan tilda yuboriladi.",
        submit: "Yuborish",
        pending: "Yuborilmoqda…",
        warning:
          "Bu soʻzlar odamning telefoniga tushadi. Ularni qaytarib olib boʻlmaydi.",
        remaining: "{count} ta belgi qoldi",
      },
      note: {
        title: "Ichki eslatma qoʻshish",
        label: "Eslatma",
        placeholder: "Keyingi operator nimani bilishi kerak.",
        hint: "Murojaat tarixida, unga tegishli boshqa hamma narsa yonida saqlanadi.",
        submit: "Eslatmani saqlash",
        pending: "Saqlanmoqda…",
        warning:
          "Buni mijoz koʻrmaydi — Telegram guruhidagi kartochka bilan ishlayotgan xodimlar ham koʻrmaydi.",
      },
      move: {
        title: "Murojaatni koʻchirish",
        body: "«{status}» ustuniga koʻchirilmoqda.",
        reopenBody:
          "Murojaat qayta ochilib, «{status}» ustuniga oʻtkazilmoqda. Yopilgan sana saqlanadi, shuning uchun shikoyat qaytgani koʻrinib turadi.",
        submit: "Koʻchirish",
        pending: "Koʻchirilmoqda…",
      },
    },
    timeline: {
      title: "Nimalar boʻldi",
      empty: "Bu murojaat bilan hali hech nima boʻlmagan",
      relayed: "Yetkazildi: {when}",
      notRelayed: "Yetkazilmagan",
      notRelayedHint:
        "Javob yozilgan, ammo mijozga yetib bormagan. U botni bloklagan boʻlishi yoki yuborilgan paytda vorker ishlamagan boʻlishi mumkin.",
      statusMove: "{from} → {to}",
      assignedTo: "Topshirildi: {username}",
      unknownAuthor: "Nomaʼlum",
      kind: {
        opened: "Murojaat ochildi",
        described: "Mijoz muammoni tavsifladi",
        statusChange: "Koʻchirildi",
        note: "Ichki eslatma",
        reply: "Mijozga javob berildi",
        assigned: "Topshirildi",
        groupPosted: "Qoʻllab-quvvatlash guruhiga yuborildi",
      },
      author: {
        customer: "Mijoz",
        operator: "Operator",
        staffGroup: "Xodim, Telegram guruhida",
        system: "Tizim",
      },
    },
    dnd: {
      instructions:
        "Probel — murojaatni olish, oʻq tugmalari — ustunni tanlash, yana probel — koʻchirish, Escape — joyiga qaytarish.",
      grabbed:
        "{reference} murojaati «{status}» ustunidan olindi. Ustunni oʻq tugmalari bilan tanlang.",
      dropped: "{reference} murojaati «{status}» ustuniga qaytarildi.",
      moved: "{reference} murojaati «{from}» dan «{to}» ga koʻchirildi.",
      cancelled:
        "Koʻchirish bekor qilindi. {reference} murojaati «{status}» ustunida qoldi.",
      blocked: "«{from}» dagi murojaatni «{to}» ga koʻchirib boʻlmaydi.",
    },
    empty: {
      title: "Bizga hech kim yozmagan",
      message:
        "Murojaat mijoz tayyor qoʻshiq ostidagi tugmani bosganda yoki botda /support deb yozganda paydo boʻladi.",
      filteredTitle: "Filtrlarga birorta murojaat mos kelmadi",
      filteredMessage:
        "Murojaatlar bor, ammo birortasi tanlangan davr yoki turga tushmadi.",
    },
    notes: {
      forbiddenMessage:
        "Sizning rolingiz buni oʻqiy olmaydi. Qayta soʻrash hech nimani oʻzgartirmaydi, faqat yana bitta rad javobini yozadi.",
      sessionEndedMessage:
        "{message} Qaytadan kiring — navbat oʻsha joyida turadi.",
      refusedFiltersMessage:
        "{message} Filtrlarni toraytiring va qayta soʻrang.",
      notFoundMessage:
        "Bunday identifikatorli murojaat yoʻq. U mijozning iltimosiga koʻra oʻchirilgan boʻlishi mumkin — murojaat anonimlashtirilmaydi, oʻchiriladi.",
      conflictTitle: "Murojaatni allaqachon koʻchirishgan",
      conflictMessage:
        "Siz oʻqib turganingizda uni boshqa birov koʻchirdi — koʻpincha xodim Telegram guruhidagi kartochkadagi tugmani bosadi. Hech nima yozilmadi, murojaat qayta oʻqilmoqda.",
      workerTitle: "Vorker bilan bogʻlanib boʻlmadi",
      workerMessage:
        "Hech nima yozilmadi. Oʻzgarish Telegram guruhidagi kartochkaga ham yetishi kerak, shuning uchun amal yarim bajarilgandan koʻra butunlay rad etiladi — aks holda doska bilan kartochka abadiy bir-biriga zid boʻlib qolardi.",
    },
    filter: {
      status: "Ustun",
      statusHint: "Murojaat hozir qayerda.",
      source: "Qayerdan ochilgan",
      sourceHint:
        "Qaysi eshikdan kelgan. Ikkalasi ham bir xil murojaat yaratadi.",
      language: "Qaysi tilda",
      languageHint:
        "Murojaat qaysi tilda ochilgan boʻlsa — javob ham oʻsha tilda yozilishi kerak.",
      assignedTo: "Kimda",
      assignedToHint:
        "Aniq nom, va ataylab qidiruv qatoriga qoʻshilmagan: «Dilnozaning murojaatlari» va «Dilnoza tilga olingan murojaatlar» — bular ikki xil savol.",
      search: "Raqam yoki soʻzlar",
      searchHint: "Raqam boʻyicha va mijozning oʻz soʻzlari boʻyicha qidiradi.",
      onlyDescribed: "Faqat tavsiflanganlar",
      onlyDescribedHint:
        "Ochilgan-u toʻldirilmagan murojaatlarni yashirish. Doskada ular umuman koʻrinmaydi.",
    },
    chips: {
      status: "Ustun",
      source: "Qayerdan ochilgan",
      language: "Qaysi tilda",
      assignedTo: "Kimda",
      search: "Qidiruv",
      onlyDescribed: "Faqat tavsiflanganlar",
      join: ", ",
    },
    groups: {
      open: "Qoʻllab-quvvatlash guruhi",
      title: "Murojaat kartochkalari qayerga yuboriladi",
      subject: "qoʻllab-quvvatlash guruhini",
      subtitle:
        "Murojaatlar baribir qayd etiladi. Bu yerda — bot yangi murojaat kartochkasini yuboradigan Telegram guruhi va u yerga yoza olishi tekshirilgan-tekshirilmagani koʻrsatiladi.",
      constraint:
        "Telegram botga guruhlar roʻyxatini bermaydi — u guruhni faqat qoʻshilganda biladi. Bot allaqachon aʼzo guruh uchun chat id qoʻying.",
      close: "Yopish",
      refresh: "Yangilash",
      known: "Bot biladigan chatlar",
      listAria: "Bot biladigan chatlar",
      loading: "Chatlar roʻyxati oʻqilmoqda…",
      emptyMessage:
        "Hozircha hech nima yozilmagan. Botni guruhga qoʻshing — guruh shu yerda paydo boʻladi, yoki quyida chat id kiriting.",
      readOnly:
        "Rolingiz guruhni koʻradi, lekin oʻzgartira olmaydi. support.group.write huquqi kerak.",
      botStatusHint:
        "Telegram bu yerda botning holati haqida oxirgi marta nima deganini koʻrsatadi. Bu dalil, ruxsat emas: bot yoza olishini faqat tekshiruv isbotlaydi.",
      current: {
        heading: "Kartochkalar yuboriladi",
        none: "Guruh tanlanmagan",
        noneHint:
          "Murojaatlar ishlaydi va mijoz raqamini oladi. Faqat Telegram kartochkasi yuborilmaydi.",
        thread: "{id} mavzusiga",
        noThread: "Guruhning oʻziga, mavzusiz",
        chosenBy: "{username} tanlagan, {when}",
      },
      row: {
        selected: "Murojaatlarni qabul qiladi",
        thread: "{id} mavzusi",
        selectAria: "Kartochkalarni {chat} ga yuborish",
      },
      type: {
        group: "Guruh",
        supergroup: "Superguruh",
        channel: "Kanal",
      },
      source: {
        membershipEvent: "Telegram aytgan",
        manual: "Qoʻlda kiritilgan",
      },
      sourceHint: {
        membershipEvent:
          "Bot bu chatga qoʻshilgan yoki undan chiqarilgan va Telegram bu haqda xabar yuborgan.",
        manual:
          "Bu chat id ni kimdir qoʻlda kiritgan. Bot rostdan shu xonada ekanini tekshiruvdan boshqa hech narsa tasdiqlamaydi.",
      },
      botStatus: {
        member: "Aʼzo",
        administrator: "Administrator",
        restricted: "Cheklangan",
        left: "Chiqib ketgan",
        kicked: "Chiqarilgan",
        unknown: "Nomaʼlum",
      },
      verification: {
        verified: "Yuborish ishlaydi",
        failed: "Yoza olmaydi",
        checking: "Tekshirilmoqda…",
        verifiedWhen: "Xabar bu chatga yetib bordi: {when}.",
        checkingHint:
          "Sinov xabari yuborilmoqda. Bir ozdan keyin yangilang; oʻzgarmasa — vorker ishlamayapti.",
      },
      actions: {
        select: "Shu yerga yuborilsin",
        recheck: "Qayta tekshirish",
        selecting: "Tanlanmoqda…",
        clear: "Guruhga yozishni toʻxtatish",
        clearing: "Toʻxtatilmoqda…",
        clearHint:
          "Murojaatlar ishlayveradi; faqat Telegram kartochkasi toʻxtaydi.",
      },
      paste: {
        heading: "Chat id orqali",
        hint:
          "Bot allaqachon aʼzo guruh uchun. Oʻsha guruhdagi xabarni chat id koʻrsatuvchi botga yuboring.",
        chatLabel: "Chat id",
        chatPlaceholder: "-1001234567890",
        chatHint: "Guruh chat id si manfiy va minus bilan boshlanadi.",
        chatIsPerson:
          "Bu guruh emas. Minussiz chat id bitta odamga tegishli, va u yerga yuborilgan kartochkalarni oʻsha odamdan boshqa hech kim koʻrmaydi.",
        threadLabel: "Mavzu id si (ixtiyoriy)",
        threadPlaceholder: "12",
        threadHint:
          "Boʻsh — guruhning oʻziga.",
        threadInvalid: "Mavzu id si — noldan katta butun son.",
        submit: "Shu yerga yuborilsin",
      },
      notes: {
        forbiddenMessage:
          "Sizning rolingiz kartochkalar qayerga yuborilishini oʻzgartira olmaydi. Qayta urinish buni oʻzgartirmaydi, har bir urinish esa rad etish sifatida yoziladi.",
        sessionEndedMessage:
          "{message} Qaytadan kiring — ekran qoldirgan joyingizda boʻladi.",
        conflictTitle: "Buni boshqa birov oldinroq oʻzgartirdi",
        conflictMessage:
          "Ayni shu daqiqada boshqa operator guruh tanladi, tanlangan guruh esa faqat bitta boʻladi. Sizning oʻzgarishingiz yozilmadi — roʻyxatni qayta oʻqing va undagi holatdan tanlang.",
        refusedTitle: "Bu chat id rad etildi",
        refusedMessage: "{message} Hech nima yozilmadi.",
        workerTitle: "Tanlandi, lekin tekshiradigan hech kim yoʻq",
        workerMessage:
          "Guruh oʻzgartirildi va oʻzgarish saqlandi. Vorker ishlamayapti, shuning uchun sinov xabari yuborilmadi — vorker paydo boʻlmaguncha bu chat tekshirilmagan qoladi.",
      },
    },
  },
  commerce: {
    title: "Savdo va aksiyalar",
    subtitle: "Narxlar, nima sotuvda va yangi foydalanuvchilar uchun xush kelibsiz sovgʻasi.",
    neverSaved: "Hali saqlanmagan — barcha qiymatlar server env fayllaridan olinadi.",
    lastSaved: "{version}-versiya, {username} saqlagan, {at}.",
    ttlNote:
      "Saqlangan oʻzgarishlar bot, sayt va Mini Appʼga taxminan {seconds} soniyada, qayta ishga tushirmasdan yetib boradi.",
    openIntentsNote:
      "Boshlangan toʻlov muddati tugaguncha ochilgan paytdagi narxini saqlaydi.",
    readOnly: "Bu sozlamalarni faqat egasi oʻzgartira oladi. Siz amaldagi qiymatlarni koʻryapsiz.",
    envUnknown:
      "Bot oxirgi ishga tushgandan beri standart qiymatlarini eʼlon qilmagan, shuning uchun baʼzilari nomaʼlum.",
    loadFailed: "Savdo sozlamalarini yuklab boʻlmadi",
    failedTitle: "Sozlamalar saqlanmadi",
    conflict:
      "Siz tahrirlayotganingizda kimdir bu sozlamalarni saqladi. Ekran qayta yuklandi — oʻzgarishingizni qaytadan kiriting.",
    saved: "{version}-versiya sifatida saqlandi.",
    prepared: "Tayyorlangan",
    preparedHint: "Funksiya chiqqanda kuchga kiradi.",
    wiringNote:
      "Tayyorlangan — funksiya chiqqanda kuchga kiradi. Bu kalit funksiyani oʻchira oladi, lekin serverda yoqilmagan funksiyani yoqa olmaydi.",
    namevideoPriceWarning:
      "0 dan yuqori narx pullik videolar chiqmaguncha Yangi yil videolarini OʻCHIQ holda ushlab turadi (NEW_YEAR_NAME_VIDEO_SPEC §2.4).",
    products: {
      song: {
        title: "Qoʻshiq",
        body: "Bitta shaxsiy qoʻshiq narxi. Oʻchiq: hech qayerda narx tugmasi yoʻq va qoʻshiq uchun toʻlov rad etiladi; krediti bor mijozlar baribir qoʻshiq yarata oladi.",
      },
      postcard: {
        title: "Otkritka",
        body: "Bitta otkritka narxi va otkritkalar sotuvdami.",
      },
      namevideo: {
        title: "Ismli Yangi yil videosi",
        body: "Ismli Yangi yil videolari taklif qilinadimi va ularning kreditdagi narxi (0 — bepul).",
      },
      welcome: {
        title: "Xush kelibsiz kreditlari",
        body: "Har bir yangi foydalanuvchiga bepul qoʻshiq kreditlari, har bir Telegram hisobiga bir marta.",
      },
    },
    fields: {
      songPriceMinor: "Qoʻshiq narxi",
      songSaleEnabled: "Qoʻshiq sotuvda",
      postcardPriceMinor: "Otkritka narxi",
      postcardSaleEnabled: "Otkritkalar sotuvda",
      namevideoEnabled: "Ismli videolar yoqilgan",
      namevideoPriceCredits: "Ismli video narxi (kredit)",
      welcomeCreditsEnabled: "Yangi foydalanuvchilarga bepul kredit berish",
      welcomeCredits: "Har bir yangi foydalanuvchiga kredit",
      welcomeDailyCap: "Kunlik chegara (kuniga sovgʻalar)",
    },
    inForce: "Amalda",
    envDefault: "Standart",
    unknown: "nomaʼlum",
    overridden: "Qayta belgilangan",
    tracksDefault: "Standart boʻyicha",
    unsaved: "Saqlanmagan",
    revert: "Standartga qaytarish",
    undo: "Bekor qilish",
    on: "Yoqilgan",
    off: "Oʻchiq",
    som: "soʻm",
    outOfRange: "{min} dan {max} gacha butun son.",
    save: "Oʻzgarishlarni saqlash",
    saveCount: "Oʻzgarishlarni saqlash: {count}",
    discard: "Bekor qilish",
    welcome: {
      since: "{at} dan beri yoqilgan: sovgʻani faqat shundan keyin yaratilgan hisoblar oladi.",
      neverOn: "Hech qachon yoqilmagan.",
      grantedToday: "Bugun berildi: {count} / {cap}",
      liability: "Kuniga eng koʻpi: {amount} soʻm",
      liabilityUnknown: "Kuniga eng koʻpi: nomaʼlum",
      rules:
        "Har bir Telegram hisobiga umrbod bitta sovgʻa. Bloklangan hisoblar va kredit tarixi bor hisoblar hech narsa olmaydi. Kunlik chegara qatʼiy emas.",
    },
    dialog: {
      title: "Savdo sozlamalari saqlansinmi?",
      body: "Bu mijozlar toʻlaydigan yoki oladigan narsani oʻzgartiradi. Oʻzgarish taxminan {seconds} soniyada kuchga kiradi va siz koʻrsatgan sabab bilan audit jurnaliga yoziladi.",
      confirm: "Oʻzgarishlarni saqlash: {count}",
      pending: "Saqlanmoqda…",
      reasonLabel: "Nega (ixtiyoriy)",
      reasonHint: "Audit jurnalida 90 kun saqlanadi. Hech qachon mijozning ismi emas.",
      stepUpNote: "Narxlar va sovgʻalarni oʻzgartirish uchun parolingizni qayta kiriting.",
      changeLine: "{field}: {from} → {to}",
      toDefault: "standart ({value})",
    },
    history: {
      title: "Tarix",
      empty: "Hali hech narsa saqlanmagan",
      version: "Versiya",
      when: "Qachon",
      by: "Kim",
      reason: "Sabab",
      changed: "Oʻzgargan",
    },
  },
};

export default uz;
