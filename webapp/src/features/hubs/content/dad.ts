/**
 * Dadamga / Песня папе — the father page (KEYWORD_RESEARCH_2026-12 §4 W6): high Russian
 * demand (`песня папе на день рождения от дочери`, §1 #14), a weak SERP and no father page
 * anywhere. uz + ru, each other's alternates. Like the mother page it has no one occasion — a
 * birthday, a jubilee or none — so the hero asks for it (hubs.ts `occasion: null`).
 *
 * Ownership (§6.2 "Father"): this page owns `tugʻilgan kuning bilan dadajonim`, `ota haqida
 * qoʻshiq`, `песня папе на день рождения (от дочери / от сына)` and `песня папе на юбилей от
 * детей и внуков`; the `Dadamga` / `Папе` items on the birthday hubs stay short and link here.
 * 23 February and 14 January (Vatan himoyachilari kuni) were not measured (§2.1 #34–35), so
 * they get no section until Wordstat shows demand (§4 W6). Several names in one song go
 * through the note, which the lyrics MAY use — the copy says the reader checks before recording.
 */
import type { Language } from "@/i18n";

import type { HubCopy } from "../types";

export const DAD: Partial<Record<Language, HubCopy>> = {
  uz_latn: {
    navLabel: "Dadamga qoʻshiq",
    teaser: "Dadaga rahmat aytadigan, ismi kuylangan qoʻshiq",
    title: "Dadamga tugʻilgan kun tabrigi — ismi bilan qoʻshiq · Bayram",
    description:
      "Dadamga tugʻilgan kun tabrigi — dadangizning ismi kuylangan qoʻshiq: qizidan, oʻgʻlidan yoki butun oiladan. Matn bepul, yozib olish {price} soʻm.",
    serviceName: "Dadaga atalgan shaxsiy qoʻshiq",
    eyebrow: "Dadaga sovgʻa",
    h1: "Dadamga qoʻshiq — tugʻilgan kuningiz bilan, dadajonim",
    lead: "Dadalar kam gapiradi, lekin hammasini eslab yuradi. Bu safar soʻzni siz ayting.",
    intro: [
      "Dadaga sovgʻa tanlash oson emas: «menga hech narsa kerak emas» deydi-da, gapni boshqa yoqqa buradi. Lekin farzandi unga atab aytgan rahmat soʻzlarini hech bir ota rad etmaydi. Bayram shu soʻzlarni qoʻshiqqa aylantiradi — dadangizning ismi, uning odatlari va sizning tilaklaringiz bilan.",
      "Siz bir-ikki ogʻiz gap yozasiz: qanday hunari bor, oila uchun nimalar qilgan, qaysi gapini hamma takrorlaydi. Qoʻshiq matni shu gaplardan yoziladi va ekranga chiqadi. Uni yozib olishdan oldin bepul oʻqiysiz; yoqmasa, boshqasini yozdirasiz.",
    ],
    sections: [
      {
        heading: "Ota haqida qoʻshiq — dadangizning ismi bilan",
        paragraphs: [
          "Ota haqida qoʻshiqlarni hamma biladi, lekin ular barcha otalar haqida. Dadangizning ismi kuylangan qoʻshiqda esa uning oʻz hikoyasi boʻladi: ertalab hammadan oldin turishi, mashinasini qanday asrashi, nevaralariga aytadigan hikoyalari.",
        ],
      },
      {
        heading: "Kimdan va qaysi kun uchun",
        items: [
          {
            title: "Qizidan",
            body: "Qizning dadaga aytadigan rahmati: bolaligida qanday erkalagani, qanday maslahatlar bergani. Akustik ballada yoki Oʻzbek estradasi, ayol ovozida.",
          },
          {
            title: "Oʻgʻlidan",
            body: "Oʻgʻillar dadaga iliq soʻzni kam aytadi — qoʻshiq siz uchun aytadi. Erkak ovozi va retro estrada yaxshi chiqadi.",
          },
          {
            title: "Butun oiladan",
            body: "Izohga kimlar nomidan ekanini yozing: «Jasur, Malika va nevaralar nomidan». Ismlar matnga qoʻshilishi mumkin — yozib olishdan oldin oʻzingiz tekshirasiz.",
          },
          {
            title: "Tugʻilgan kuniga",
            body: "Tabrik, rahmat va tilaklar bir qoʻshiqda — dasturxon atrofida hamma birga tinglaydi.",
            link: "birthday",
          },
          {
            title: "Yubileyiga",
            body: "Qoʻshiqda yosh aytilmaydi, shuning uchun oʻtgan yillar haqida yozing: nimalarni qurdi, kimlarni oʻqitdi, oilani qanday birlashtirdi.",
          },
        ],
      },
      {
        heading: "Tugʻilgan kuning bilan, dadajonim: tabrik soʻzlari",
        paragraphs: [
          "Yoqqan soʻzlarni izohga yozing — qoʻshiq matni shular asosida yoziladi, uni koʻrish esa bepul.",
        ],
        items: [
          {
            title: "Rahmat aytish uchun",
            body: "«Dadajonim, tugʻilgan kuningiz bilan! Biz uchun qilgan har bir mehnatingiz uchun rahmat.» «Siz bizning tayanchimizsiz — doim shunday qoling.» «Bolaligimda oʻrgatgan saboqlaringizni endi oʻz farzandlarimga oʻrgataman.»",
          },
          {
            title: "Tilak bildirish uchun",
            body: "«Sizga mustahkam sogʻlik, uzoq umr va xotirjam kunlar tilayman.» «Nevaralaringizning quvonchini koʻrib yuring.» «Tugʻilgan kuningiz bilan, dadajon — kulgingiz uyimizdan arimasin!»",
          },
        ],
      },
    ],
    how: [
      {
        title: "Sabab va ism",
        body: "Sababni tanlang va dadangizni qanday chaqirsangiz, shunday yozing: «Dadajon», «Ota» yoki ismi bilan.",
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
      "Dadangiz mashinada nimani tinglasa, shunga yaqin uslubni tanlang: retro estrada, Oʻzbek estradasi yoki xalq ohangi. Bobolar uchun shashmaqom ham chiroyli chiqadi.",
    faq: [
      {
        question: "Dadaga qoʻshiq qancha turadi?",
        answer:
          "Bitta qoʻshiq {price} soʻm. Matnni bepul oʻqiysiz va kerak boʻlsa boshqasini yozdirasiz; pul faqat yozib olish uchun toʻlanadi.",
      },
      {
        question: "Dadamga qoʻshiqni MP3 qilib olsa boʻladimi?",
        answer:
          "Ha. Tayyor qoʻshiqni MP3 qilib yuklab olib, oʻzingiz qoʻyib berasiz, Telegramda yuborasiz yoki havola orqali ulashasiz.",
      },
      {
        question: "Bobomga ham atasa boʻladimi?",
        answer:
          "Albatta. Ism maydoniga bobongizning ismini yoki «Bobojon» deb yozing; uslublardan xalq ohangi yoki shashmaqom yaxshi mos keladi.",
      },
    ],
  },

  ru: {
    navLabel: "Песня папе",
    teaser: "Песня-благодарность с именем папы",
    title: "Песня папе на день рождения — от дочери и сына · Bayram",
    description:
      "Песня папе на день рождения от дочери, сына или всей семьи — с его именем и вашими словами. На юбилей — от детей и внуков. Текст бесплатно, запись {price} сум.",
    serviceName: "Песня папе в подарок",
    eyebrow: "Подарок папе",
    h1: "Песня папе на день рождения — с его именем",
    lead: "Папы говорят мало, но помнят всё. В этот раз слова скажете вы.",
    intro: [
      "Папе сложно выбрать подарок: «мне ничего не нужно» — и разговор переходит на другое. Но от слов благодарности, сказанных именно ему, не откажется ни один отец. Bayram превращает эти слова в песню: с папиным именем, его привычками и тем, что вы давно хотели сказать.",
      "Вы пишете пару фраз: что он умеет делать руками, что сделал для семьи, какую фразу за ним повторяют все. Из них пишется текст песни, и он появляется на экране. Вы читаете его бесплатно, до записи; не понравится — попросите другой вариант.",
    ],
    sections: [
      {
        heading: "Песня папе на день рождения",
        items: [
          {
            title: "От дочери",
            body: "Песня от дочери может тронуть папу до слёз — и трогают в ней не громкие слова, а настоящие детали: как он учил кататься на велосипеде, что говорил перед экзаменом, как ждал вас у школы. Хороши акустическая баллада или узбекская эстрада, женский голос.",
          },
          {
            title: "От сына",
            body: "Сыновья редко говорят отцу тёплые слова — песня скажет их за вас. Напишите, чему он вас научил и за что вы им гордитесь; выберите мужской голос и ретро-эстраду.",
          },
          {
            title: "От всей семьи",
            body: "В комментарии перечислите, от кого песня: «от Малики, Жасура и внуков». Имена могут войти в текст — вы увидите это до записи.",
          },
        ],
      },
      {
        heading: "Песня папе на юбилей от детей и внуков",
        paragraphs: [
          "На юбилей папе дарят песню от всей семьи. В поле имени впишите, как вы его зовёте, — «папа», «Дадажон» или его имя, — а в комментарии напишите, от кого песня. Возраст в песне не называют, поэтому напишите о прожитых годах: что он построил, кого вырастил, чем знаменит в махалле.",
        ],
      },
      {
        heading: "Что написать о папе",
        paragraphs: [
          "Не общие слова, а то, что есть только в вашей семье: «по субботам чинит всё, что сломалось за неделю», «знает каждую дорогу в области», «до сих пор звонит спросить, заправлена ли машина». Две-три такие фразы — и папа узнает в песне себя.",
        ],
      },
    ],
    how: [
      {
        title: "Повод и имя",
        body: "Выберите повод и напишите, как вы зовёте папу.",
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
      "Выберите то, что папа слушает в машине: ретро-эстраду, узбекскую эстраду или народный мотив. Для дедушки красиво звучит шашмаком.",
    faq: [
      {
        question: "Сколько стоит песня папе?",
        answer:
          "Одна песня — {price} сум. Текст вы читаете бесплатно и при желании просите другой вариант; платите только за запись.",
      },
      {
        question: "Можно ли песню папе от всех детей и внуков?",
        answer:
          "Да. Напишите в комментарии, от кого песня, — имена могут войти в текст; вы проверите это до записи.",
      },
      {
        question: "Можно ли песню папе на узбекском?",
        answer:
          "Да. Выберите узбекский язык песни — текст будет латиницей или кириллицей, а сайт может остаться русским.",
      },
      {
        question: "А дедушке можно?",
        answer:
          "Конечно. Напишите его имя или «дедуля»; из стилей хорошо подойдут народный мотив или шашмаком.",
      },
    ],
  },
};
