/**
 * 8 Mart — the highest of the "tabrik" phrases over five years, live by early February
 * (SEO_AND_LLM_SEO_RESEARCH §3.4, §6.1 row 5). uz + ru. Like Yangi yil, the occasion is the
 * generic `holiday` and the day's name rides in the note (`noteSeed`).
 *
 * 8 Mart, Ramazon hayiti and Navroʻz fall within about two weeks of each other in March 2027
 * (§3.4); this page names none of the others — no festive copy for a religious day without
 * the owner (§3.4 blocklist), and the lyric rules forbid religion anyway.
 *
 * KEYWORD_RESEARCH_2026-12 §3.17–§3.18 (refresh by 25 January; peak ~1–8 March): the uz title
 * leads with `8 Mart qoʻshiqlari`, with a greeting block for mothers and teachers (8 March for
 * the women who teach — not the retired Teachers' Day occasion); the ru title with
 * `песня на 8 марта маме`, and a song from several children goes through the note. The songs
 * the listicles name are not listed: none were checked, and a wrong title is worse than none.
 */
import type { Language } from "@/i18n";

import type { HubCopy } from "../types";

export const WOMENS_DAY: Partial<Record<Language, HubCopy>> = {
  uz_latn: {
    navLabel: "8 Mart qoʻshigʻi",
    teaser: "Onaga, opaga, ayolga — ismi bilan",
    title: "8 Mart qoʻshiqlari — onaga, opaga, ismi bilan · Bayram",
    description:
      "8 Mart tabrik qoʻshigʻi onaga, opaga, ayolga — ismi bilan. Matnni bepul koʻrasiz, yozib olish {price} soʻm. Oʻzbek, rus yoki ingliz tilida.",
    serviceName: "8 Mart tabrik qoʻshigʻi ismi bilan",
    eyebrow: "8 Mart sovgʻasi",
    h1: "8 Mart tabrik qoʻshigʻi — onaga, opaga, ayolga",
    noteSeed: "8 Mart.",
    lead: "Gul bir necha kunda soʻladi. Uning ismi kuylangan qoʻshiq esa qoladi.",
    intro: [
      "8 Mart kuni telefonlar lola va mimoza rasmlariga toʻlib ketadi, tabriklar bir-biridan farq qilmaydi. Shu kuni onangiz, ayolingiz yoki opangizga faqat unga atalgan qoʻshiq yuboring: unda uning ismi, odatlari va siz aytmoqchi boʻlgan rahmat soʻzlari kuylanadi.",
      "Siz ism va bir-ikki ogʻiz gap yozasiz. Shu sahifadan boshlasangiz, izohda «8 Mart» soʻzi turadi — uni oʻchirmang: qoʻshiq qaysi kun uchun ekanini shundan bilamiz. Matn ekranga chiqadi va har bir soʻzni yozib olishdan oldin bepul oʻqiysiz; yoqmasa, boshqasini yozdirasiz.",
      "Bu kuni odatda bir nechta qoʻshiq kerak boʻladi: onaga, buviga, opa-singilga. Har biriga alohida qoʻshiq, oʻz ismi bilan yozdirasiz.",
    ],
    sections: [
      {
        heading: "8 Mart qoʻshigʻini kimga atash mumkin",
        items: [
          {
            title: "Onamga",
            body: "Butun umr qilgan gʻamxoʻrligi uchun rahmat — Oʻzbek estradasi yoki xalq ohangida.",
            link: "mum",
          },
          {
            title: "Ayolimga",
            body: "Oilangiz, birga oʻtgan yillar va unga minnatdorligingiz haqida — akustik ballada yoki duet.",
          },
          {
            title: "Opamga va singlimga",
            body: "Bolalikdagi voqealar va uning odatlari haqida quvnoq pop qoʻshiq.",
          },
          {
            title: "Buvimga",
            body: "Shashmaqom yoki xalq ohangida — buvisiga atalgan qoʻshiqni butun oila tinglaydi.",
          },
          {
            title: "Ustozimga",
            body: "Oʻqituvchi yoki murabbiyga hurmat bilan: uning darslari, iboralari va oʻrgatganlari haqida.",
          },
        ],
      },
      {
        heading: "8 Mart qoʻshiqlari — onalar va ayollar haqida",
        paragraphs: [
          "8 Mart kuni onalar va ayollar haqidagi tanish qoʻshiqlar hamma joyda yangraydi: radioda, ishxonada, maktab tadbirlarida. Ular chiroyli, lekin hammaga bir xil — birortasida onangiz yoki ayolingizning ismi yoʻq.",
          "Ismi bilan yozilgan qoʻshiq esa faqat unga atalgan. U MP3 fayl boʻlib keladi: dasturxonda qoʻyib berasiz, Telegramda yuborasiz yoki u oʻzi telefonida saqlab qoʻyadi.",
        ],
      },
      {
        heading: "8 Mart tabriklari onalar va ustozlar uchun",
        paragraphs: [
          "Tabrik soʻzlari kerak boʻlsa, quyidagilardan birini izohga yozing — qoʻshiq matni shular asosida yoziladi, uni koʻrish esa bepul.",
        ],
        items: [
          {
            title: "Onalarga",
            body: "«Onajon, 8 Mart bilan! Sizning mehringiz — bizning eng katta boyligimiz.» «Bahor kabi doim yashnab yuring, sogʻ-salomat boʻling.» «Har bir kunimiz sizning gʻamxoʻrligingiz bilan boshlanadi — rahmat.»",
          },
          {
            title: "Ustozlarga",
            body: "«Hurmatli ustoz, 8 Mart muborak boʻlsin! Bergan bilimingiz va sabringiz uchun rahmat.» «Darslaringiz bizga nafaqat fanni, balki hayotni ham oʻrgatdi.» «Sizga sogʻlik va shogirdlaringizning yutuqlaridan quvonishni tilaymiz.»",
          },
          {
            title: "Opa-singil va dugonalarga",
            body: "«8 Mart bilan, opajon! Kulgingiz hech qachon soʻnmasin.» «Dugonajon, bahor senga yangi orzular olib kelsin.»",
          },
        ],
      },
      {
        heading: "Oldindan tayyorlab qoʻying",
        paragraphs: [
          "8 Mart arafasida hamma bir vaqtda tabrik izlaydi. Qoʻshiqni bir necha kun oldin tayyorlab qoʻysangiz, u «Qoʻshiqlarim» boʻlimida saqlanadi — 8 Mart kuni faqat yuborish qoladi.",
        ],
        // The other March day (KEYWORD_RESEARCH_2026-12 §4 W8).
        more: { label: "Navroʻz tabrigi ham — 21-mart uchun qoʻshiq", link: "navroz" },
      },
    ],
    how: [
      {
        title: "Ism va izoh",
        body: "Kimga atalganini yozing. Izohdagi «8 Mart» soʻzini qoldiring.",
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
      "8 Martga yengil uslublar mos keladi: pop, Oʻzbek estradasi, akustik ballada. Buvilar uchun — xalq ohangi yoki shashmaqom.",
    faq: [
      {
        question: "8 Mart qoʻshigʻi qancha turadi?",
        answer:
          "Bitta qoʻshiq {price} soʻm. Matnni bepul oʻqiysiz va kerak boʻlsa boshqasini yozdirasiz; pul faqat yozib olish uchun toʻlanadi.",
      },
      {
        question: "Qoʻshiq 8 Mart haqida ekanini qayerdan bilasiz?",
        answer:
          "Izohdan. Shu sahifadan boshlasangiz, izohga «8 Mart» soʻzi oʻzi yoziladi — uni qoldirib, yoniga bir-ikki tilak qoʻshing.",
      },
      {
        question: "Bir nechta odamga buyurtma qilsa boʻladimi?",
        answer: "Ha. Har bir odamga alohida qoʻshiq, oʻz ismi bilan; har biri {price} soʻm.",
      },
    ],
  },

  ru: {
    navLabel: "Песня на 8 Марта",
    teaser: "Маме, жене, сестре — с её именем",
    title: "Песня на 8 Марта маме, жене — с именем · Bayram",
    description:
      "Песня-поздравление на 8 Марта с именем мамы, жены или сестры. Текст — бесплатно, запись — {price} сум. На узбекском, русском или английском.",
    serviceName: "Песня на 8 Марта с именем",
    eyebrow: "Подарок на 8 Марта",
    h1: "Песня на 8 Марта с именем — маме, жене, сестре",
    noteSeed: "8 Марта.",
    lead: "Цветы завянут через несколько дней. Песня с её именем останется.",
    intro: [
      "Восьмого марта телефоны заполняются тюльпанами и мимозами, и все поздравления похожи друг на друга. В этот день отправьте маме, жене или сестре песню, написанную только для неё: с её именем, привычками и словами благодарности, которые вы давно хотели сказать.",
      "Вы пишете имя и пару фраз. Если начать с этой страницы, в комментарии уже будет написано «8 Марта» — не стирайте: так мы узнаем, к какому празднику песня. Текст появится на экране, и каждое слово вы прочитаете бесплатно, до записи; не понравится — попросите другой.",
      "В этот день обычно нужно несколько песен: маме, бабушке, сестре. Каждой — своя песня, со своим именем.",
    ],
    sections: [
      {
        heading: "Кому подарить песню на 8 Марта",
        items: [
          {
            title: "Маме",
            body: "Спасибо за заботу длиною в жизнь — в стиле узбекской эстрады или народного мотива.",
            link: "mum",
          },
          {
            title: "Маме от детей",
            body: "Одна песня от всех детей сразу: впишите мамино имя, а в комментарии — имена детей. Они могут войти в текст — вы увидите это до записи.",
          },
          {
            title: "Жене",
            body: "О семье, о годах вместе и о том, за что вы ей благодарны, — акустической балладой или дуэтом.",
            link: "wife",
          },
          {
            title: "Сестре",
            body: "Весёлая поп-песня о детстве и её привычках.",
          },
          {
            title: "Бабушке",
            body: "Шашмаком или народный мотив — такую песню слушает вся семья.",
          },
          {
            title: "Учительнице",
            body: "С уважением: о её уроках, любимых фразах и том, чему она научила.",
          },
        ],
      },
      {
        heading: "Подготовьте заранее",
        paragraphs: [
          "Накануне 8 Марта поздравления ищут все сразу. Подготовьте песню за несколько дней — она сохранится в разделе «Мои песни», и в праздник останется только отправить её.",
        ],
      },
    ],
    how: [
      {
        title: "Имя и комментарий",
        body: "Напишите, для кого песня. Слова «8 Марта» в комментарии оставьте.",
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
      "К весеннему празднику подходят лёгкие стили: поп, узбекская эстрада, акустическая баллада. Для бабушки — народный мотив или шашмаком.",
    faq: [
      {
        question: "Сколько стоит песня на 8 Марта?",
        answer:
          "Одна песня — {price} сум. Текст вы читаете бесплатно и при желании просите другой вариант; платите только за запись.",
      },
      {
        question: "Как вы узнаете, что песня к 8 Марта?",
        answer:
          "Из комментария. Если начать с этой страницы, слова «8 Марта» появятся в нём сами — оставьте их и добавьте пару пожеланий.",
      },
      {
        question: "Можно заказать песни для нескольких человек?",
        answer: "Да. Каждому — отдельная песня со своим именем; каждая стоит {price} сум.",
      },
    ],
  },
};
