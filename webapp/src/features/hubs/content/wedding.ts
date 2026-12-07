/**
 * Toʻy — an evergreen occasion and, with parents, where willingness to pay peaks
 * (SEO_AND_LLM_SEO_RESEARCH §6.1 row 4, §3.4). uz + ru, and en (wave 2).
 *
 * The wizard takes ONE name: "Dilnoza va Jasur" in the name field is read as a three-word
 * name and sung as "Dilnoza Va Jasur". So the copy says plainly to put one name in the field
 * and the other in the note, and promises no more than that the note's name may be used —
 * which is also why no title says "names" (KEYWORD_RESEARCH_2026-12 §3.14–§3.16 proposed it).
 *
 * KEYWORD_RESEARCH_2026-12 §3.14–§3.16: `kelin kuyov uchun qoʻshiq` and the entrance moment,
 * original `toʻyga tabrik` lines; the ru items carry who gives the song to whom; an Uzbek-
 * language section for the toʻy. No Sunnat toʻyi item (§3.14 proposed one): the lyric and
 * moderation rules refuse religious material, and whether a circumcision-feast note passes
 * them is unchecked — it needs a product check before a page promises it (§4 W9).
 */
import type { Language } from "@/i18n";

import type { HubCopy } from "../types";

export const WEDDING: Partial<Record<Language, HubCopy>> = {
  uz_latn: {
    navLabel: "Toʻyga qoʻshiq",
    teaser: "Kelin-kuyovga atalgan, ismi kuylangan sovgʻa",
    title: "Toʻyga qoʻshiq — kelin kuyov uchun, ismi bilan · Bayram",
    description:
      "Kelin kuyov uchun qoʻshiq — ismi kuylangan toʻy sovgʻasi: doʻstlardan, opa-singildan, ota-onadan. Matnni bepul koʻrasiz, yozib olish {price} soʻm.",
    serviceName: "Toʻy uchun shaxsiy qoʻshiq",
    eyebrow: "Toʻy sovgʻasi",
    h1: "Toʻyga qoʻshiq — kelin-kuyov ismi bilan",
    lead: "Toʻydagi sovgʻalar unutiladi. Ular uchun yozilgan qoʻshiq esa yillar oʻtib ham qayta tinglanadi.",
    intro: [
      "Toʻyda bir xil qoʻshiqlar yangraydi, sovgʻalar ham bir-biriga oʻxshaydi. Faqat ular uchun yozilgan qoʻshiq esa bitta boʻladi: unda kelin yoki kuyovning ismi, ular qanday tanishgani va yaqinlarining tilaklari kuylanadi. Bunday qoʻshiqni doʻstlar, opa-singillar yoki ota-onalar sovgʻa qiladi.",
      "Siz ism va bir-ikki ogʻiz gap yozasiz: ular qayerda tanishgan, bir-birida nimani qadrlaydi, yangi oilaga nima tilaysiz. Qoʻshiq matni shu gaplardan yoziladi va ekranga chiqadi. Har bir soʻzni yozib olishdan oldin bepul oʻqiysiz; yoqmasa, boshqasini yozdirasiz.",
      "Tayyor qoʻshiqni toʻy kuni yaqinlar davrasida qoʻyib berasiz, Telegramda yuborasiz yoki MP3 qilib saqlab qoʻyasiz.",
    ],
    sections: [
      {
        heading: "Kelin va kuyovning ismini qanday yozish kerak",
        paragraphs: [
          "Ism maydoniga bitta ism yozing — qoʻshiq kimga koʻproq atalgan boʻlsa, oʻshaniki: dugonangiz kelin boʻlsa, uning ismi. Ikkinchisining ismini izohda ayting, masalan: «kuyovning ismi Jasur, ular universitetda tanishgan». Ismni uyda qanday chaqirsangiz, shunday yozing.",
        ],
      },
      {
        heading: "Kim sovgʻa qiladi",
        items: [
          {
            title: "Doʻstlar va dugonalar",
            body: "Hazil aralash, ular haqidagi kulgili voqealar va eng yaxshi tilaklar bilan.",
          },
          {
            title: "Opa-singil va aka-uka",
            body: "Bolalikdan beri yonida boʻlgan odamning samimiy tilaklari.",
          },
          {
            title: "Ota-ona",
            body: "Farzandiga oq yoʻl va baxt tilagi — Oʻzbek estradasi yoki xalq ohangida.",
          },
          {
            title: "Toʻy yilligiga",
            body: "Birinchi yoki yigirmanchi yillik uchun «Yubiley» sababini tanlang va birga oʻtgan yillar haqida yozing.",
          },
        ],
      },
      {
        heading: "Kelin-kuyov kirib kelishi uchun qoʻshiq",
        paragraphs: [
          "Toʻyning eng hayajonli lahzasi — kelin-kuyovning davraga kirib kelishi. Shu lahzada ular uchun yozilgan qoʻshiq yangrasa, mehmonlar uni birinchi marta eshitadi va qoʻshiqda kelin yoki kuyovning ismini tanib oladi.",
          "Kirib kelish uchun duet ovozi va Oʻzbek estradasi uslubi yaxshi mos keladi. MP3 faylni toʻyxona yoki DJga oldindan bering va qoʻshiqni oʻzingiz bir marta oxirigacha eshitib chiqing.",
        ],
      },
      {
        heading: "Toʻyga tabrik — soʻz bilan emas, qoʻshiq bilan",
        paragraphs: [
          "Toʻyga tabrik soʻzlari kerak boʻlsa, quyidagilardan birini izohga yozing — qoʻshiq matni shular asosida yoziladi, uni koʻrish esa bepul.",
        ],
        items: [
          {
            title: "Doʻstlardan",
            body: "«Baxtingiz bir umrlik boʻlsin, yangi oilangizga tinchlik va totuvlik tilaymiz!» «Bugundan boshlab yoʻlingiz bitta — u doim yorugʻ boʻlsin.» «Bir-biringizga boʻlgan mehringiz yillar oʻtgan sari mustahkamlanib borsin.»",
          },
          {
            title: "Ota-onadan",
            body: "«Farzandim, oq yoʻl! Oilangiz mustahkam, xonadoningiz farzandlar bilan toʻla boʻlsin.» «Bir-biringizni asrang, bir-biringizni hurmat qiling — bizning tilagimiz shu.»",
          },
          {
            title: "Opa-singil va aka-ukadan",
            body: "«Ukajonim, toʻying muborak! Bolalikdagidek, endi ham yoningdaman.» «Opajon, baxtli boʻling — bugun siz hammadan chiroylisiz.»",
          },
        ],
      },
    ],
    how: [
      {
        title: "Ism va izoh",
        body: "Bitta ismni maydonga, ikkinchisini izohga yozing.",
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
      "Toʻy uchun Oʻzbek estradasi, raqs elektronikasi yoki pop yaxshi mos keladi; ota-onalar sovgʻasi uchun — xalq ohangi yoki shashmaqom. Duet ovozi kelin-kuyovga ayniqsa yarashadi.",
    faq: [
      {
        question: "Toʻyga qoʻshiq qancha turadi?",
        answer:
          "Bitta qoʻshiq {price} soʻm. Matnni bepul oʻqiysiz va kerak boʻlsa boshqasini yozdirasiz; pul faqat yozib olish uchun toʻlanadi.",
      },
      {
        question: "Ikkala ism ham kuylanadimi?",
        answer:
          "Ism maydonidagi ism qoʻshiqning asosiy qismida albatta kuylanadi. Ikkinchi ismni izohga yozsangiz, u matnga qoʻshilishi mumkin — yozib olishdan oldin matnda oʻzingiz tekshirasiz.",
      },
      {
        question: "Kelin-kuyov kirib kelishiga qoʻyib bersa boʻladimi?",
        answer:
          "Ha. MP3 faylni yuklab olib, toʻyxona yoki DJga oldindan bering. Kirib kelish uchun duet ovozi va Oʻzbek estradasi yaxshi mos keladi; qoʻshiqni oldindan oxirigacha eshitib chiqing.",
      },
      {
        question: "Nikoh toʻyi uchun ham boʻladimi?",
        answer:
          "Ha. Qoʻshiq toʻyning istalgan qismiga mos: nikoh toʻyi, kelin salom yoki toʻydan keyingi oila davrasi. Qaysi biri uchun ekanini izohga yozing.",
      },
    ],
  },

  ru: {
    navLabel: "Песня на свадьбу",
    teaser: "Подарок молодым — песня с именем",
    title: "Песня в подарок на свадьбу — с именем · Bayram",
    description:
      "Песня на свадьбу с именем невесты или жениха — подарок от друзей и родных. Текст — бесплатно, запись — {price} сум.",
    serviceName: "Песня на свадьбу в подарок",
    eyebrow: "Подарок на свадьбу",
    h1: "Песня на свадьбу в подарок",
    lead: "Конверты и сервизы забудутся. Песню, написанную для них, переслушают и через годы.",
    intro: [
      "На свадьбе звучат одни и те же песни, а подарки похожи друг на друга. Песня, написанная только для них, — одна: в ней имя невесты или жениха, история их знакомства и пожелания близких. Такую песню дарят друзья, сёстры и братья, родители.",
      "Вы пишете имя и пару фраз: где они познакомились, что ценят друг в друге, чего вы желаете новой семье. По ним пишется текст песни, и он появляется на экране. Каждое слово вы читаете бесплатно, до записи; не понравится — попросите другой вариант.",
      "Готовую песню можно включить на свадьбе в кругу близких, отправить в Telegram или сохранить в MP3.",
    ],
    sections: [
      {
        heading: "Как написать имена жениха и невесты",
        paragraphs: [
          "В поле имени впишите одно имя — того, кому песня посвящена в первую очередь: если невеста ваша подруга, то её. Второе имя напишите в комментарии, например: «жениха зовут Жасур, познакомились в университете». Как имя написано, так его и споют.",
        ],
      },
      {
        heading: "Кто дарит такую песню",
        items: [
          {
            title: "Дочери от мамы",
            body: "Напутствие и благодарность: какой она росла, какой стала и чего мама желает новой семье. Хороши узбекская эстрада или народный мотив.",
          },
          {
            title: "Сыну от мамы",
            body: "Мамины слова сыну в день свадьбы — о детстве, о гордости и о том, как беречь семью.",
          },
          {
            title: "Сестре или брату на свадьбу",
            body: "Искренние пожелания от того, кто рядом с самого детства, — с общими воспоминаниями.",
          },
          {
            title: "Подруге на свадьбу",
            body: "Подруге или другу — с юмором, смешными историями о паре и самыми тёплыми пожеланиями.",
          },
          {
            title: "Молодожёнам от родителей",
            body: "Напутствие и пожелание счастья от обоих родителей — в стиле узбекской эстрады или народного мотива.",
          },
          {
            title: "На годовщину свадьбы",
            body: "Выберите повод «Юбилей» и напишите о годах, прожитых вместе.",
          },
        ],
      },
      {
        heading: "Песня на свадьбу на узбекском — для тоя",
        paragraphs: [
          "На узбекской свадьбе — тое — много гостей, и многие из них говорят по-узбекски. Песню можно заказать на узбекском, даже если вы читаете эту страницу по-русски: язык песни выбирается отдельно, текст — латиницей или кириллицей. Для тоя хорошо подходят узбекская эстрада и дуэт.",
        ],
      },
    ],
    how: [
      {
        title: "Имя и комментарий",
        body: "Одно имя — в поле, второе — в комментарий.",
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
      "Для свадьбы хороши узбекская эстрада, танцевальная электроника и поп; для подарка от родителей — народный мотив или шашмаком. Дуэт особенно к лицу молодым.",
    faq: [
      {
        question: "Сколько стоит песня на свадьбу?",
        answer:
          "Одна песня — {price} сум. Текст вы читаете бесплатно и при желании просите другой вариант; платите только за запись.",
      },
      {
        question: "Споют оба имени?",
        answer:
          "Имя из поля обязательно прозвучит в песне. Второе имя из комментария может войти в текст — вы увидите это до записи.",
      },
      {
        question: "Можно включить песню на свадьбе?",
        answer: "Да. Скачайте MP3 и включите на свадьбе или в кругу семьи.",
      },
      {
        question: "Можно ли песню на свадьбу на узбекском языке?",
        answer:
          "Да. Выберите узбекский язык песни — текст будет латиницей или кириллицей; для тоя хорошо подходят узбекская эстрада и дуэт.",
      },
      {
        question: "Подойдёт ли на годовщину свадьбы?",
        answer: "Да. Выберите повод «Юбилей» и напишите, какая это годовщина и что вы пережили вместе.",
      },
    ],
  },

  en: {
    navLabel: "Wedding song",
    teaser: "A gift for the couple, with a name sung in it",
    title: "Wedding song gift — for the couple, with a name · Bayram",
    description:
      "A wedding gift: a song with the bride's or groom's name in it, from friends or family. Lyrics free; the recording is {price} UZS.",
    serviceName: "Personalized wedding song",
    eyebrow: "A wedding gift",
    h1: "A wedding song for the bride and groom",
    lead: "The envelopes and dinner sets are forgotten. A song written for them gets played for years.",
    intro: [
      "Every wedding plays the same songs, and the gifts look alike. A song written only for them is one of a kind: it sings the bride's or groom's name, how they met and what the people closest to them wish them. Friends, siblings and parents give it.",
      "You write a name and a few lines: where they met, what they love in each other, what you wish the new family. The lyrics are written from that and appear on screen. You read every word for free before anything is recorded, and ask for another version if they don't feel right.",
    ],
    sections: [
      {
        heading: "How to write the names",
        paragraphs: [
          "Put one name in the name field — whoever the song is mainly for — and the other in the note: “the groom is Jasur, they met at university”. The name is sung the way you write it, so write what the family calls them.",
        ],
      },
      {
        heading: "Who gives it",
        items: [
          { title: "Friends", body: "Funny stories about the couple and the warmest wishes." },
          { title: "Siblings", body: "Heartfelt wishes from someone who has been there since childhood." },
          { title: "Parents", body: "A blessing for the road ahead, in Uzbek pop or Uzbek folk." },
        ],
      },
      {
        heading: "A wedding song for your brother or sister, from you",
        paragraphs: [
          "At an Uzbek wedding — a toʻy — the family gives the couple something personal. A song from a brother or sister, with the name sung and the childhood you shared in the lyrics, is a gift nobody else can give. Put their name in the name field and a few memories in the note.",
        ],
      },
      {
        heading: "An anniversary song for your parents",
        paragraphs: [
          "For your parents' anniversary, pick “Anniversary” and write about their years together: how they met, what they built, what the family owes them. One name goes in the name field — your mother's or your father's — and the other in the note.",
        ],
      },
    ],
    how: [
      {
        title: "Name and note",
        body: "One name in the field, the other in the note.",
      },
      {
        title: "Style and voice",
        body: "Pick one of ten styles and a female, male or duet voice.",
      },
      {
        title: "Read the words, then we record",
        body: "The lyrics are free. After you pay, the song is recorded and also sent to you on Telegram.",
      },
    ],
    genresLine:
      "Uzbek pop, dance or pop suit a wedding; for a gift from the parents, Uzbek folk or shashmaqom. A duet suits the couple especially well.",
    faq: [
      {
        question: "How much does a wedding song cost?",
        answer:
          "One song is {price} UZS. You read the lyrics for free and can ask for another version; you pay only for the recording.",
      },
      {
        question: "Will both names be sung?",
        answer:
          "The name in the name field is always sung. The second name, from the note, may be worked into the lyrics — you will see it before anything is recorded.",
      },
    ],
  },
};
