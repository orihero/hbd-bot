/**
 * Onamga — the recipient hub (SEO_AND_LLM_SEO_RESEARCH §6.1 row 3): mother is the top theme
 * in the channel-video brief and a parent is where willingness to pay peaks (§4.4). uz + ru,
 * and en (wave 2). It has no one occasion — a birthday, 8 Mart, a jubilee or none — so the
 * hero asks for it (hubs.ts `occasion: null`).
 */
import type { Language } from "@/i18n";

import type { HubCopy } from "../types";

export const MUM: Partial<Record<Language, HubCopy>> = {
  uz_latn: {
    navLabel: "Onamga qoʻshiq",
    teaser: "Onaga rahmat aytadigan, ismi kuylangan qoʻshiq",
    title: "Onamga qoʻshiq — tugʻilgan kun va 8 Mart uchun · Bayram",
    description:
      "Onangizga atalgan, ismi kuylangan qoʻshiq: tugʻilgan kun, 8 Mart yoki shunchaki rahmat uchun. Matn bepul, yozib olish {price} soʻm.",
    serviceName: "Onaga atalgan shaxsiy qoʻshiq",
    eyebrow: "Onaga sovgʻa",
    h1: "Onamga qoʻshiq — tugʻilgan kun va 8 Mart uchun",
    lead: "Onangiz sizga butun umr alla aytib kelgan. Endi navbat sizda.",
    intro: [
      "Onaga sovgʻa tanlash qiyin: «hech narsa kerak emas, oʻzing sogʻ boʻl» deydi. Lekin bitta sovgʻani hech bir ona rad etmaydi — farzandi unga atab aytgan rahmat soʻzlarini. Bayram shu soʻzlarni qoʻshiqqa aylantiradi: onangizning ismi, uning odatlari va siz koʻpdan beri aytmoqchi boʻlgan gaplar bilan.",
      "Siz bir-ikki ogʻiz gap yozasiz: qanday ovqatlar pishiradi, nimani doim takrorlaydi, bolaligingizdan nimani eslaysiz. Qoʻshiq matni shu gaplardan yoziladi va ekranga chiqadi. Har bir soʻzni yozib olishdan oldin bepul oʻqiysiz; yoqmasa, boshqasini yozdirasiz.",
      "Ism siz yozganingizdek kuylanadi. Onangizni ismi bilan emas, «Oyijon», «Onajon» yoki «Ayajon» deb chaqirsangiz, shunday yozing. Uzoqda yashasangiz, qoʻshiqni Telegramda yuborasiz — u ovozingizni eshitgandek boʻladi.",
    ],
    sections: [
      {
        heading: "Qaysi kun uchun",
        items: [
          {
            title: "Tugʻilgan kuniga",
            body: "Tabrik, rahmat va tilaklar bir qoʻshiqda — dasturxon atrofida hamma birga tinglaydi.",
            link: "birthday",
          },
          {
            title: "8 Martga",
            body: "Bahor bayramida onaga, buviga va opaga atab yozilgan tabrik qoʻshigʻi.",
            link: "womensDay",
          },
          {
            title: "Yubileyiga",
            body: "Qoʻshiqda yosh aytilmaydi, shuning uchun oʻtgan yillar haqida yozing: nimalarni koʻrdi, nimalarga erishdi, oilani qanday birlashtirdi.",
          },
          {
            title: "Shunchaki rahmat uchun",
            body: "Sabab shart emas: «Sababsiz»ni tanlab, unga minnatdorligingizni yozing.",
          },
        ],
      },
      {
        heading: "Onangiz haqida nima yozish kerak",
        paragraphs: [
          "Umumiy soʻzlar emas, faqat sizning oilangizga xos tafsilotlar: «ertalab hammadan oldin turib, non yopadi», «telefonda doim ‹ovqat yedingmi?› deb soʻraydi», «bizni deb oʻqishini tashlagan». Ikki-uchta shunday gap qoʻshiqni onangiz oʻzini taniydigan qoʻshiqqa aylantiradi.",
        ],
      },
    ],
    how: [
      {
        title: "Sabab va ism",
        body: "Sababni tanlang va onangizni qanday chaqirsangiz, shunday yozing.",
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
      "Onangiz radioda nimani tinglasa, shunga yaqin uslubni tanlang: Oʻzbek estradasi, xalq ohangi yoki retro estrada. Buvilar uchun shashmaqom ham chiroyli chiqadi.",
    faq: [
      {
        question: "Onaga qoʻshiq qancha turadi?",
        answer:
          "Bitta qoʻshiq {price} soʻm. Matnni bepul oʻqiysiz va kerak boʻlsa boshqasini yozdirasiz; pul faqat yozib olish uchun toʻlanadi.",
      },
      {
        question: "Onam qoʻshiqni qanday eshitadi?",
        answer:
          "Tayyor qoʻshiqni Telegramda yuborasiz, havola orqali ulashasiz yoki MP3 qilib yuklab olib, oʻzingiz qoʻyib berasiz.",
      },
      {
        question: "Buvimga ham atasa boʻladimi?",
        answer:
          "Albatta. Ism maydoniga buvingizning ismini yoki «Buvijon» deb yozing; uslublardan xalq ohangi yoki shashmaqom yaxshi mos keladi.",
      },
    ],
  },

  ru: {
    navLabel: "Песня маме",
    teaser: "Песня-благодарность с именем мамы",
    title: "Песня маме в подарок — с её именем · Bayram",
    description:
      "Песня для мамы с её именем: на день рождения, 8 Марта или просто так. Текст — бесплатно, запись — {price} сум.",
    serviceName: "Песня маме в подарок",
    eyebrow: "Подарок маме",
    h1: "Песня маме в подарок",
    lead: "Мама пела вам колыбельные. Теперь ваша очередь.",
    intro: [
      "Маме сложно выбрать подарок: «мне ничего не нужно, лишь бы ты был здоров». Но от одного подарка не откажется ни одна мама — от слов благодарности, сказанных именно ей. Bayram превращает эти слова в песню: с маминым именем, её привычками и тем, что вы давно хотели сказать.",
      "Вы пишете пару фраз: что она готовит, что повторяет каждый день, что вы помните из детства. Из них пишется текст песни, и он появляется на экране. Каждое слово вы читаете бесплатно, до записи; не понравится — попросите другой вариант.",
      "Имя споют так, как вы его напишете. Если вы зовёте её «мамуля», «Ойижон» или «Онажон», так и напишите. Живёте далеко — отправьте песню в Telegram: это почти как услышать ваш голос дома.",
    ],
    sections: [
      {
        heading: "К какому поводу",
        items: [
          {
            title: "На день рождения",
            body: "Поздравление, благодарность и пожелания в одной песне — её слушают всей семьёй за столом.",
            link: "birthday",
          },
          {
            title: "На 8 Марта",
            body: "Весенний праздник: песня-поздравление маме, бабушке, сестре.",
            link: "womensDay",
          },
          {
            title: "На юбилей",
            body: "Возраст в песне не называют, поэтому напишите о прожитых годах: что она пережила, чего добилась, как держит семью вместе.",
          },
          {
            title: "Просто так",
            body: "Повод не нужен: выберите «Без повода» и напишите, за что вы ей благодарны.",
          },
        ],
      },
      {
        heading: "Что написать о маме",
        paragraphs: [
          "Не общие слова, а то, что есть только в вашей семье: «встаёт раньше всех и печёт лепёшки», «по телефону всегда спрашивает: ты поел?», «ради нас бросила учёбу». Две-три такие фразы — и мама узнает в песне себя.",
        ],
      },
    ],
    how: [
      {
        title: "Повод и имя",
        body: "Выберите повод и напишите, как вы зовёте маму.",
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
      "Выберите то, что мама слушает по радио: узбекскую эстраду, народный мотив или ретро-эстраду. Для бабушки красиво звучит шашмаком.",
    faq: [
      {
        question: "Сколько стоит песня для мамы?",
        answer:
          "Одна песня — {price} сум. Текст вы читаете бесплатно и при желании просите другой вариант; платите только за запись.",
      },
      {
        question: "Как мама услышит песню?",
        answer:
          "Отправьте её в Telegram, поделитесь ссылкой или скачайте MP3 и включите сами.",
      },
      {
        question: "А бабушке можно?",
        answer:
          "Конечно. Напишите её имя или «бабуля»; из стилей хорошо подойдут народный мотив или шашмаком.",
      },
    ],
  },

  en: {
    navLabel: "Song for mom",
    teaser: "A thank-you song with her name in it",
    title: "Song for mom with her name — a gift · Bayram",
    description:
      "A song for your mom with her name in it — for her birthday, 8 March or just to say thank you. Lyrics free; the recording is {price} UZS.",
    serviceName: "Personalized song for mom",
    eyebrow: "A gift for mom",
    h1: "A song for mom, with her name in it",
    lead: "She sang you lullabies for years. Now it's your turn.",
    intro: [
      "Moms are hard to buy for: “I don't need anything, just be well.” But no mother turns down one gift — her child's thank-you, said to her alone. Bayram turns those words into a song, with her name, her habits and the things you have meant to tell her for a long time.",
      "You write a few lines: what she cooks, what she always says, what you remember from childhood. The lyrics are written from that and appear on screen. You read every word for free before anything is recorded, and ask for another version if they don't feel right.",
      "The name is sung exactly as you type it, so write what you call her — “Mom”, “Mama” or her name. If you live far away, send the song on Telegram.",
    ],
    sections: [
      {
        heading: "For which day",
        items: [
          {
            title: "Her birthday",
            body: "Wishes and thanks in one song, played with the whole family at the table.",
            link: "birthday",
          },
          {
            title: "8 March",
            body: "International Women's Day is a big holiday in Uzbekistan — a song for mom, grandma or a sister.",
            link: "womensDay",
          },
          {
            title: "A milestone birthday",
            body: "The song never mentions an age, so write about the years instead: what she has lived through and built.",
          },
          {
            title: "No reason at all",
            body: "Pick “No occasion” and simply write what you are grateful for.",
          },
        ],
      },
    ],
    how: [
      {
        title: "Occasion and name",
        body: "Pick the occasion and type what you call her.",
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
      "Pick what she listens to on the radio: Uzbek pop, Uzbek folk or retro estrada. Shashmaqom suits a grandmother beautifully.",
    faq: [
      {
        question: "How much does a song for mom cost?",
        answer:
          "One song is {price} UZS. You read the lyrics for free and can ask for another version; you pay only for the recording.",
      },
      {
        question: "How will she hear it?",
        answer: "Send it on Telegram, share a link, or download the MP3 and play it yourself.",
      },
    ],
  },
};
