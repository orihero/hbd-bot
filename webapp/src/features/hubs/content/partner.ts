/**
 * The partner pages (KEYWORD_RESEARCH_2026-12 §4 W7): `/sevgilimga` in Uzbek, and in Russian
 * two pages, `/ru/pesnya-muzhu` and `/ru/pesnya-zhene`, as the row's slugs list them. They are
 * not translations of one another — `sevgilim` is a sweetheart, `муж` / `жена` a spouse, and
 * the searches differ — so each is its own page with no hreflang alternate. One page per
 * person covers the birthday, New Year and 14 February (§4 W7: Valentine's is folded in, not a
 * page of its own), so the hero asks for the occasion (hubs.ts `occasion: null`).
 *
 * **What the song can promise.** The lyric rules forbid romantic content (pipeline.prompts
 * `_SHARED_RULES` rule 3), so no line here promises a love song: the pages sell a warm,
 * specific song about the person and the life you share, and the FAQ says plainly that open
 * declarations of love are not written into the lyrics.
 *
 * Ownership (§6.2 "Partner"): `/sevgilimga` owns `tugʻilgan kuning bilan sevgilim` and
 * `sevgilimga tabrik / sovgʻa`; the `Sevgilimga` items on /tugilgan-kun and /yangi-yil stay short
 * and link here. The ru pages own `песня мужу (на день рождения, от жены)`, `песня любимому
 * мужу` and `песня жене на день рождения / от мужа` — never the bare `песня жене`, which is
 * a homophone search (§6.1: Женевьева).
 */
import type { Language } from "@/i18n";

import type { HubCopy } from "../types";

export const SWEETHEART: Partial<Record<Language, HubCopy>> = {
  uz_latn: {
    navLabel: "Sevgilimga qoʻshiq",
    teaser: "Sevgilingizga ismi kuylangan tabrik",
    title: "Tugʻilgan kuning bilan, sevgilim — tabrik qoʻshigʻi · Bayram",
    description:
      "Sevgilimga tabrik va sovgʻa: uning ismi kuylangan qoʻshiq — tugʻilgan kun, Yangi yil yoki 14-fevral uchun. Matn bepul, yozib olish {price} soʻm.",
    serviceName: "Sevgiliga atalgan shaxsiy qoʻshiq",
    eyebrow: "Sevgilingizga sovgʻa",
    h1: "Sevgilimga qoʻshiq — tugʻilgan kun, Yangi yil va 14-fevral uchun",
    lead: "Gul soʻlib qoladi. Oʻz ismi kuylangan qoʻshiq esa telefonida qoladi.",
    intro: [
      "Sevgilingizga sovgʻa tanlaganda koʻpchilik bir xil narsani oʻylaydi: gul, atir, ayiqcha. Ularni har kim har kimga sovgʻa qiladi. Uning ismi kuylangan qoʻshiq esa faqat unga tegishli — birga oʻtkazgan kunlaringiz, uning kulgisi va siz aytmoqchi boʻlgan gaplar bilan.",
      "Siz ism va bir-ikki ogʻiz gap yozasiz: qayerda tanishgansiz, uning qaysi odati sizni kuldiradi, unga nima tilaysiz. Qoʻshiq matni shu gaplardan yoziladi va ekranga chiqadi; uni yozib olishdan oldin bepul oʻqiysiz. Yoqmasa, boshqasini yozdirasiz.",
    ],
    sections: [
      {
        heading: "Tugʻilgan kun tabriklari sevgilimga",
        paragraphs: [
          "Tabrik soʻzlari kerak boʻlsa, quyidagilardan birini oling yoki oʻzingiznikini yozing. Yoqqanini izohga qoʻshing — qoʻshiq matni shu soʻzlar asosida yoziladi.",
        ],
        items: [
          {
            title: "Qizga",
            body: "«Tugʻilgan kuning bilan, sevgilim! Kulging har kunimni yoritadi.» «Sen bilan tanishgan kunim — eng omadli kunim.» «Bu yil barcha orzularing roʻyobga chiqsin.»",
          },
          {
            title: "Yigitga",
            body: "«Tugʻilgan kuning muborak! Doim yonimda boʻlganing uchun rahmat.» «Hamisha shunday gʻamxoʻr va quvnoq boʻl.» «Bu yil oʻzing orzu qilgan ishni boshla — omad senga kulib boqsin.»",
          },
        ],
      },
      {
        heading: "Qaysi kun uchun",
        items: [
          {
            title: "Tugʻilgan kuniga",
            body: "Uning ismi, sevimli mashgʻuloti va birga kulgan kunlaringiz — samimiy pop yoki akustik ballada uslubida.",
            link: "birthday",
          },
          {
            title: "Yangi yilga",
            body: "Birga kutib olayotgan Yangi yil va kelgusi yilga rejalaringiz haqida. Izohga «Yangi yil» deb yozing.",
            link: "newYear",
          },
          {
            title: "14-fevralga",
            body: "Uning sizga qanchalik aziz ekanini aytadigan iliq qoʻshiq: birga koʻrgan joylaringiz, faqat ikkalangiz tushunadigan hazillar.",
          },
          {
            title: "Sababsiz",
            body: "Sabab shart emas: «Sababsiz»ni tanlab, unga rahmat aytmoqchi boʻlgan gaplaringizni yozing.",
          },
        ],
      },
      {
        heading: "Sevgilimga sovgʻa: nega qoʻshiq",
        paragraphs: [
          "Qoʻshiq Telegramga keladi: uni uchrashuvda telefondan qoʻyib berasiz, xabar qilib yuborasiz yoki MP3 qilib saqlab qoʻyasiz. Uzoqda boʻlsangiz ham, sovgʻa oʻsha kuniyoq yetib boradi.",
          "Eng yaxshi qoʻshiqlar aniq tafsilotlardan chiqadi: «ertalab choyni doim menga birinchi quyadi», «metroda tanishganmiz», «mushugimizni hammadan ortiq yaxshi koʻradi». Ikki-uchta shunday gap umumiy tilaklardan koʻra koʻproq ish beradi.",
        ],
      },
    ],
    how: [
      {
        title: "Sabab va ism",
        body: "Sababni tanlang va uni qanday chaqirsangiz, shunday yozing.",
      },
      {
        title: "Uslub va ovoz",
        body: "Oʻn xil uslubdan birini va ayol, erkak yoki duet ovozini tanlaysiz.",
      },
      {
        title: "Soʻzlarni oʻqing, keyin yozib olamiz",
        body: "Matnni bepul koʻrasiz. Toʻlovdan soʻng qoʻshiq yozib olinadi va Telegramga ham keladi.",
      },
    ],
    genresLine:
      "Sevgilingizga pop, akustik ballada yoki jaz launj yaxshi mos keladi; quvnoq qoʻshiq uchun — raqs elektronikasi.",
    faq: [
      {
        question: "Sevgilimga qoʻshiq qancha turadi?",
        answer:
          "Bitta qoʻshiq {price} soʻm. Matnni bepul oʻqiysiz va kerak boʻlsa boshqasini yozdirasiz; pul faqat yozib olish uchun toʻlanadi.",
      },
      {
        question: "Qoʻshiq sevgi haqida boʻladimi?",
        answer:
          "Qoʻshiq iliq va samimiy boʻladi: u haqida, birga oʻtgan kunlaringiz va tilaklaringiz haqida. Ochiq sevgi izhorlari va ishqiy soʻzlar matnga yozilmaydi — qoʻshiqni oila davrasida ham bemalol qoʻyib berish mumkin.",
      },
      {
        question: "Erkalab chaqiradigan ismini yozsam boʻladimi?",
        answer:
          "Ha. Uni qanday chaqirsangiz, shunday yozing. Matnni yozib olishdan oldin oʻqib, ism toʻgʻri turganini tekshirasiz.",
      },
    ],
  },
};

export const HUSBAND: Partial<Record<Language, HubCopy>> = {
  ru: {
    navLabel: "Песня мужу",
    teaser: "Песня-подарок мужу с его именем",
    title: "Песня мужу на день рождения — от жены, с именем · Bayram",
    description:
      "Песня любимому мужу на день рождения или годовщину — от жены, с его именем и вашими словами. Текст бесплатно, запись {price} сум.",
    serviceName: "Песня мужу в подарок",
    eyebrow: "Подарок мужу",
    h1: "Песня мужу на день рождения — с его именем",
    lead: "Галстук забудется. Песню со своим именем он будет включать друзьям.",
    intro: [
      "Мужу трудно выбрать подарок: всё нужное он покупает себе сам, а на вопрос «что тебе подарить?» отвечает «ничего». Песня с его именем — подарок, который не купишь в магазине: в ней ваши общие годы, его привычки и то, за что вы ему благодарны.",
      "Вы пишете пару фраз: где познакомились, чем он вас смешит, что он делает для семьи. Из них пишется текст песни, и он появляется на экране. Вы читаете его бесплатно, до записи; не понравится — попросите другой вариант.",
    ],
    sections: [
      {
        heading: "Песня любимому мужу — за что вы ему благодарны",
        paragraphs: [
          "Песня получается тёплой, когда в ней есть то, что знаете только вы: «по субботам готовит плов на всю семью», «помнит, какой чай я люблю», «научил сына рыбачить». Две-три такие фразы — и муж узнает в песне себя.",
          "Песня до слёз получается не из громких слов, а из настоящих воспоминаний: первая съёмная квартира, рождение детей, трудный год, который вы прошли вместе.",
        ],
      },
      {
        heading: "Песня мужу от жены и детей",
        paragraphs: [
          "Подарок можно сделать от всей семьи: в комментарии напишите, от кого песня, — «от Лолы и детей, Сардора и Малики». Имена могут войти в текст, вы увидите это до записи. С детьми хорошо звучат дуэт или весёлая поп-песня.",
        ],
      },
      {
        heading: "К какому поводу",
        items: [
          {
            title: "На день рождения",
            body: "Его имя, его словечки и ваши пожелания — в стиле узбекской эстрады, рока или ретро-эстрады.",
            link: "birthday",
          },
          {
            title: "На годовщину свадьбы",
            body: "О годах вместе: как познакомились, какой была свадьба, что пережили вдвоём.",
            link: "wedding",
          },
          {
            title: "На 14 февраля",
            body: "Тёплая песня-благодарность вместо открытки: за что он вам дорог и что вы цените в нём каждый день.",
          },
          {
            title: "Просто так",
            body: "Повод не нужен: выберите «Без повода» и напишите, за что вы ему благодарны.",
          },
        ],
      },
    ],
    how: [
      {
        title: "Повод и имя",
        body: "Выберите повод и напишите, как вы его зовёте дома.",
      },
      {
        title: "Стиль и голос",
        body: "Выберите один из десяти стилей и голос: женский, мужской или дуэт.",
      },
      {
        title: "Прочитайте слова — потом запишем",
        body: "Текст — бесплатно. После оплаты песню запишут, и она придёт и в Telegram.",
      },
    ],
    genresLine:
      "Мужьям обычно нравятся узбекская эстрада, ретро-эстрада или рок; на годовщину — акустическая баллада или дуэт.",
    faq: [
      {
        question: "Сколько стоит песня мужу?",
        answer:
          "Одна песня — {price} сум. Текст вы читаете бесплатно и при желании просите другой вариант; платите только за запись.",
      },
      {
        question: "Песня будет о любви?",
        answer:
          "Песня будет тёплой и личной: о нём, о ваших общих годах и о том, за что вы благодарны. Откровенно романтических признаний в текстах нет — такую песню можно включить при всей семье.",
      },
      {
        question: "Можно ли песню мужу на узбекском?",
        answer:
          "Да. Выберите узбекский язык песни — текст будет латиницей или кириллицей, а сайт может остаться русским.",
      },
    ],
  },
};

export const WIFE: Partial<Record<Language, HubCopy>> = {
  ru: {
    // Never the bare `песня жене` (§6.1): every label carries `от мужа` or `на день рождения`.
    navLabel: "Песня жене от мужа",
    teaser: "Песня-подарок жене с её именем",
    title: "Песня жене на день рождения — от мужа, с именем · Bayram",
    description:
      "Песня жене на день рождения от мужа — с её именем и вашими словами: на день рождения, годовщину или 8 Марта. Текст бесплатно, запись {price} сум.",
    serviceName: "Песня жене в подарок от мужа",
    eyebrow: "Подарок жене",
    h1: "Песня жене на день рождения — с её именем",
    lead: "Цветы завянут через неделю. Песню со своим именем она сохранит.",
    intro: [
      "Мужчинам часто трудно говорить жене тёплые слова — и ещё труднее выбрать подарок, который её удивит. Песня с её именем делает и то и другое: вы пишете пару фраз, а песня говорит их за вас — о ваших годах вместе, о доме, который она держит, и о том, за что вы ей благодарны.",
      "Из ваших фраз пишется текст песни, и он появляется на экране. Вы читаете его бесплатно, до записи; не понравится — попросите другой вариант. Готовая песня приходит в Telegram, её можно скачать в MP3.",
    ],
    sections: [
      {
        heading: "Песня жене от мужа — что в неё написать",
        paragraphs: [
          "Красиво говорить не нужно. Напишите простые вещи, которые знаете только вы: «встаёт раньше всех, чтобы собрать детей в школу», «смеётся громче всех над моими шутками», «каждую весну сажает цветы на балконе». Из таких деталей и получается песня, в которой она узнает себя.",
        ],
      },
      {
        heading: "Песня жене от мужа и детей",
        paragraphs: [
          "Подарок можно сделать от всей семьи: в комментарии напишите, от кого песня, — «от Жасура и детей, Лолы и Тимура». Имена могут войти в текст, вы увидите это до записи. Для такой песни хорош дуэт: мужской и женский голос вместе.",
        ],
      },
      {
        heading: "К какому поводу",
        items: [
          {
            title: "На день рождения",
            body: "Её имя, её любимые слова и ваши пожелания — поп, акустическая баллада или узбекская эстрада.",
            link: "birthday",
          },
          {
            title: "На 8 Марта",
            body: "Весенний праздник: песня жене вместо дежурной открытки, можно от вас и детей.",
            link: "womensDay",
          },
          {
            title: "На годовщину свадьбы",
            body: "О годах вместе: как познакомились, какой была свадьба, что пережили вдвоём.",
            link: "wedding",
          },
          {
            title: "Просто так",
            body: "Повод не нужен: выберите «Без повода» и напишите, за что вы ей благодарны.",
          },
        ],
      },
    ],
    how: [
      {
        title: "Повод и имя",
        body: "Выберите повод и напишите, как вы её зовёте дома.",
      },
      {
        title: "Стиль и голос",
        body: "Выберите один из десяти стилей и голос: женский, мужской или дуэт.",
      },
      {
        title: "Прочитайте слова — потом запишем",
        body: "Текст — бесплатно. После оплаты песню запишут, и она придёт и в Telegram.",
      },
    ],
    genresLine:
      "Жене подойдут акустическая баллада, поп или джаз-лаунж; на годовщину красиво звучит дуэт.",
    faq: [
      {
        question: "Сколько стоит песня жене?",
        answer:
          "Одна песня — {price} сум. Текст вы читаете бесплатно и при желании просите другой вариант; платите только за запись.",
      },
      {
        question: "Песня будет о любви?",
        answer:
          "Песня будет тёплой и личной: о ней, о ваших общих годах и о том, за что вы благодарны. Откровенно романтических признаний в текстах нет — такую песню можно включить при всей семье.",
      },
      {
        question: "Я не умею писать красиво — что делать?",
        answer:
          "Пишите, как говорите: две-три простые фразы о жене. Текст песни напишут по ним, вы прочитаете его бесплатно и при желании попросите другой вариант.",
      },
    ],
  },
};
