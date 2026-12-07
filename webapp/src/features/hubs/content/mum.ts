/**
 * Onamga — the recipient hub (SEO_AND_LLM_SEO_RESEARCH §6.1 row 3): mother is the top theme
 * in the channel-video brief and a parent is where willingness to pay peaks (§4.4). uz + ru,
 * and en (wave 2). It has no one occasion — a birthday, 8 Mart, a jubilee or none — so the
 * hero asks for it (hubs.ts `occasion: null`).
 *
 * KEYWORD_RESEARCH_2026-12 §3.11–§3.13: the mother pages own `onajonim, tugʻilgan kuningiz
 * bilan`, `onalar haqida qoʻshiq`, `песня маме на день рождения` (with `от дочери / от сына`)
 * and `песня маме на юбилей (от детей и внуков)` (§6.2). Several names in one song go through
 * the note, which the lyrics MAY use — the copy says the reader checks before recording.
 */
import type { Language } from "@/i18n";

import type { HubCopy } from "../types";

export const MUM: Partial<Record<Language, HubCopy>> = {
  uz_latn: {
    navLabel: "Onamga qoʻshiq",
    teaser: "Onaga rahmat aytadigan, ismi kuylangan qoʻshiq",
    title: "Onamga qoʻshiq — onajonim, tugʻilgan kuningiz bilan · Bayram",
    description:
      "Onajonim, tugʻilgan kuningiz bilan — onangizning ismi kuylangan qoʻshiq: tugʻilgan kun, 8 Mart yoki shunchaki rahmat uchun. Matn bepul, yozib olish {price} soʻm.",
    serviceName: "Onaga atalgan shaxsiy qoʻshiq",
    eyebrow: "Onaga sovgʻa",
    h1: "Onamga qoʻshiq — tugʻilgan kun va 8 Mart uchun",
    lead: "Bolaligingizda onangiz sizga alla aytgan. Endi navbat sizda.",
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
            body: "8 Mart kuni onaga, buviga va opaga atab yozilgan tabrik qoʻshigʻi.",
            link: "womensDay",
          },
          {
            title: "Yubileyiga",
            body: "Qoʻshiqda yosh aytilmaydi, shuning uchun oʻtgan yillar haqida yozing: nimalarni koʻrdi, nimalarga erishdi, oilani qanday birlashtirdi.",
          },
          {
            // /hayit owns `hayit tabrigi onamga`; this only points there (KEYWORD_RESEARCH_2026-12 §6.2).
            title: "Hayitda",
            body: "Hayit kuni oila yigʻilganda qoʻyib beriladigan, onangizga rahmat aytadigan qoʻshiq.",
            link: "hayit",
          },
          {
            title: "Shunchaki rahmat uchun",
            body: "Sabab shart emas: «Sababsiz»ni tanlab, unga minnatdorligingizni yozing.",
          },
        ],
      },
      {
        heading: "Onalar haqida qoʻshiq — onangizning ismi bilan",
        paragraphs: [
          "Onalar haqida qoʻshiqlar koʻp: ularni hamma biladi va hamma yaxshi koʻradi. Lekin ular barcha onalar haqida — sizning onangiz haqida emas. Shunday qoʻshiqni qoʻyib berganingizda, onangiz unda oʻz hayotini emas, hammaga tanish soʻzlarni eshitadi.",
          "Onangizning ismi kuylangan qoʻshiqda esa uning oʻz hikoyasi boʻladi: sizni qanday katta qilgani, qaysi taomini hamma soʻraydi, telefonda nima deb soʻraydi. Bunday qoʻshiq onalar haqida emas — bitta onaga atalgan.",
        ],
      },
      {
        heading: "Onajonim, tugʻilgan kuningiz bilan: tabrik soʻzlari",
        paragraphs: [
          "Onangizga aytmoqchi boʻlgan soʻzlarni topolmayapsizmi? Quyidagilardan birini oling va izohga yozing — qoʻshiq matni shu soʻzlar asosida yoziladi, uni koʻrish esa bepul.",
        ],
        items: [
          {
            title: "Rahmat aytish uchun",
            body: "«Onajonim, tugʻilgan kuningiz bilan! Biz uchun qilgan har bir ishingiz uchun rahmat.» «Uyimizdagi har bir issiq kun — sizning mehringiz.» «Siz bizga hayotni oʻrgatdingiz, endi navbat bizda — sizni asrash.»",
          },
          {
            title: "Tilak bildirish uchun",
            body: "«Sizga sogʻlik, uzoq umr va har kuni farzandlaringizning quvonchini koʻrishni tilayman.» «Yuzingizdan tabassum arimasin, onajon.» «Dasturxoningiz doim nevaralaringiz bilan gavjum boʻlsin.»",
          },
          {
            title: "Uzoqdan tabriklash uchun",
            body: "«Oyijon, uzoqdaman, lekin yuragim doim siz bilan.» «Bugun yoningizda boʻlolmadim — bu qoʻshiq mening oʻrnimga sizni quchoqlab qoʻysin.» «Tez orada uyga qaytib, oʻzim tabriklayman.»",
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
        question: "Onamga qoʻshiqni MP3 qilib olsa boʻladimi?",
        answer:
          "Ha. Tayyor qoʻshiqni MP3 qilib yuklab olib, oʻzingiz qoʻyib berasiz, Telegramda yuborasiz yoki havola orqali ulashasiz.",
      },
      {
        question: "Bir nechta farzand nomidan yozsa boʻladimi?",
        answer:
          "Ha. Izohga kimlar nomidan ekanini yozing, masalan: «Malika, Jasur va Dilnoza nomidan». Ismlar matnga qoʻshilishi mumkin — yozib olishdan oldin matnda oʻzingiz tekshirasiz.",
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
    title: "Песня маме на день рождения — с её именем · Bayram",
    description:
      "Песня маме на день рождения или юбилей — с её именем, от дочери, сына или всей семьи. Текст — бесплатно, запись — {price} сум.",
    serviceName: "Песня маме в подарок",
    eyebrow: "Подарок маме",
    h1: "Песня маме в подарок — на день рождения и юбилей",
    lead: "Мама пела вам колыбельные. Теперь ваша очередь.",
    intro: [
      "Маме сложно выбрать подарок: «мне ничего не нужно, лишь бы ты был здоров». Но от одного подарка не откажется ни одна мама — от слов благодарности, сказанных именно ей. Bayram превращает эти слова в песню: с маминым именем, её привычками и тем, что вы давно хотели сказать.",
      "Вы пишете пару фраз: что она готовит, что повторяет каждый день, что вы помните из детства. Из них пишется текст песни, и он появляется на экране. Каждое слово вы читаете бесплатно, до записи; не понравится — попросите другой вариант.",
      "Имя споют так, как вы его напишете. Если вы зовёте её «мамуля», «Ойижон» или «Онажон», так и напишите. Живёте далеко — отправьте песню в Telegram: это почти как услышать ваш голос дома.",
    ],
    sections: [
      {
        heading: "Песня маме на день рождения",
        items: [
          {
            title: "От дочери",
            body: "Песня, в которой дочь говорит маме то, что трудно сказать вслух: спасибо за терпение, за советы, за всё, чему она научила. Хороши акустическая баллада или узбекская эстрада.",
          },
          {
            title: "От сына",
            body: "Сыновья редко говорят маме тёплые слова — песня скажет их за вас. Напишите, чем она гордится и что вы помните из детства; выберите мужской голос.",
          },
        ],
      },
      {
        heading: "Песня маме на юбилей от детей и внуков",
        paragraphs: [
          "На юбилей маме часто дарят песню от всей семьи. В поле имени впишите мамино имя или «мамуля», а в комментарии перечислите, от кого песня: «от Малики, Жасура и внуков Сардора и Лолы». Имена из комментария могут войти в текст — вы увидите это до записи.",
          "Возраст в песне не называют, поэтому напишите о прожитых годах: что она пережила, чего добилась, как держит семью вместе.",
        ],
      },
      {
        heading: "К другому поводу",
        items: [
          {
            title: "На 8 Марта",
            body: "Весенний праздник: песня-поздравление маме, бабушке, сестре.",
            link: "womensDay",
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
        question: "Можно ли песню маме от всех детей и внуков?",
        answer:
          "Да. Напишите в комментарии, от кого песня, — имена могут войти в текст; вы проверите это до записи.",
      },
      {
        question: "Можно ли песню маме на узбекском?",
        answer:
          "Да. Выберите узбекский язык песни — текст будет латиницей или кириллицей. Маме, которая говорит по-узбекски, такая песня особенно дорога.",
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
    title: "Birthday song for mom — from daughter or son · Bayram",
    description:
      "A birthday song for your mom with her name in it — from her daughter, son or the whole family. Lyrics free; the recording is {price} UZS.",
    serviceName: "Personalized song for mom",
    eyebrow: "A gift for mom",
    h1: "A birthday song for mom, with her name in it",
    lead: "She sang you lullabies for years. Now it's your turn.",
    intro: [
      "Moms are hard to buy for: “I don't need anything, just be well.” But no mother turns down one gift — her child's thank-you, said to her alone. Bayram turns those words into a song, with her name, her habits and the things you have meant to tell her for a long time.",
      "You write a few lines: what she cooks, what she always says, what you remember from childhood. The lyrics are written from that and appear on screen. You read every word for free before anything is recorded, and ask for another version if they don't feel right.",
      "The name is sung the way you write it, so write what you call her — “Mom”, “Mama” or her name. If you live far away, send the song on Telegram.",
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
      {
        question: "Can it be from me and my siblings together?",
        answer:
          "Yes. Write in the note who it is from — “from Malika, Jasur and the grandchildren”. The names may be worked into the lyrics; you will see them before anything is recorded.",
      },
    ],
  },
};
