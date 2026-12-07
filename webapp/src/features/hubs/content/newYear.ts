/**
 * Yangi yil — the most urgent hub: its search peak is 31 December (SEO_AND_LLM_SEO_RESEARCH
 * §3.4, §6.1 row 1). uz + ru. The occasion is the generic `holiday`, so the hub seeds the
 * wizard's note with the day's name (`noteSeed`) — the lyrics only know it is New Year from
 * there — and the copy asks the reader to keep it.
 */
import type { Language } from "@/i18n";

import type { HubCopy } from "../types";

export const NEW_YEAR: Partial<Record<Language, HubCopy>> = {
  uz_latn: {
    navLabel: "Yangi yil qoʻshigʻi",
    teaser: "Ismi kuylangan Yangi yil tabrigi",
    title: "Yangi yil tabrik qoʻshigʻi — ismi bilan · Bayram",
    description:
      "Yaqiningiz ismi kuylangan Yangi yil tabrik qoʻshigʻi. Matnni bepul koʻrasiz, yozib olish {price} soʻm. Oʻzbek, rus yoki ingliz tilida.",
    serviceName: "Yangi yil tabrik qoʻshigʻi ismi bilan",
    eyebrow: "Yangi yil sovgʻasi",
    h1: "Yangi yil tabrik qoʻshigʻi — ismi bilan",
    noteSeed: "Yangi yil.",
    lead: "Bu yil tabrikni tayyor rasm bilan emas, uning ismi kuylangan qoʻshiq bilan yuboring.",
    intro: [
      "Yangi yil kechasi telefonlar bir xil tabriklarga toʻlib ketadi: bir xil rasmlar, bir xil sheʼrlar, guruhdan guruhga aylanib yurgan oʻsha videolar. Shunday kechada faqat bitta odamga atab yozilgan qoʻshiq ajralib turadi. Unda uning ismi, oʻtayotgan yilning esda qolgan voqealari va yangi yilga tilaklaringiz kuylanadi.",
      "Bayram shunday qoʻshiqni siz aytib bergan gaplar asosida yozadi. Siz ism va bir-ikki ogʻiz gap yozasiz: bu yil nima oʻzgardi, nimaga erishdi, yangi yilda unga nima tilaysiz. Qoʻshiq matni ekranga chiqadi va uni yozib olishdan oldin bepul oʻqib chiqasiz. Yoqmasa, boshqasini yozdirasiz.",
      "Tayyor qoʻshiqni dasturxon atrofida qoʻyib berish, Telegramda yuborish yoki MP3 qilib saqlab qoʻyish mumkin. Uzoqda — boshqa shaharda yoki chet elda Yangi yilni kutib olayotgan yaqiningiz uchun bu ayniqsa yaxshi sovgʻa: masofa qisqarmaydi, lekin uyning ovozi yetib boradi.",
    ],
    sections: [
      {
        heading: "Yangi yil qoʻshigʻini kimga atash mumkin",
        items: [
          {
            title: "Onaga va dadaga",
            body: "Bir yil davomidagi gʻamxoʻrligi uchun rahmat va sogʻlik tilagi. Ota-onaga Oʻzbek estradasi yoki xalq ohangi yaxshi mos keladi.",
            link: "mum",
          },
          {
            title: "Turmush oʻrtogʻingizga",
            body: "Birga oʻtgan yil, birga koʻrgan quvonchlar va kelgusi yilga rejalaringiz haqida — akustik ballada yoki duet ovozida.",
          },
          {
            title: "Farzandingizga",
            body: "Archa, Qorbobo va sovgʻalar haqida quvnoq qoʻshiq. Bola oʻz ismini qoʻshiqda eshitib, uni yana qoʻyib berishni soʻraydi.",
          },
          {
            title: "Uzoqdagi yaqinlarga",
            body: "Rossiyada, Koreyada yoki boshqa shaharda ishlayotgan aka-ukangiz, opa-singlingiz uchun — uyni, oilani va qaytib kelishini kutayotganingizni eslatadigan qoʻshiq.",
          },
          {
            title: "Hamkasblar va doʻstlarga",
            body: "Hazil aralash qoʻshiq: yil davomidagi kulgili voqealar, umumiy loyihalar, ofisdagi odatlar.",
          },
        ],
      },
      {
        heading: "Izohga nimalarni yozish kerak",
        paragraphs: [
          "Qoʻshiq qanchalik shaxsiy chiqishi siz yozgan bir-ikki gapga bogʻliq. Shu sahifadan boshlasangiz, izohda «Yangi yil» soʻzi turadi — uni oʻchirmang: qoʻshiq qaysi kun uchun ekanini shundan bilamiz. Yoniga bir-ikkita aniq tafsilot qoʻshing: «bu yil haydovchilik guvohnomasini oldi», «har kuni ertalab hammamizga choy damlaydi», «yangi yilda uyli boʻlishini tilayman».",
          "Aniq tafsilotlar «baxtli boʻl, omadli boʻl» kabi umumiy tilaklardan koʻra yaxshiroq ishlaydi: qoʻshiqni eshitgan odam unda oʻzini taniydi.",
        ],
      },
    ],
    how: [
      {
        title: "Ism va izoh",
        body: "Kimga atalganini va u haqda bir-ikki ogʻiz gap yozing. Izohdagi «Yangi yil» soʻzini qoldiring.",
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
      "Yangi yil uchun quvnoq uslublar yaxshi: raqs elektronikasi, pop yoki Oʻzbek estradasi. Eski kunlarni eslatish uchun — retro estrada.",
    faq: [
      {
        question: "Yangi yil tabrik qoʻshigʻi qancha turadi?",
        answer:
          "Bitta qoʻshiq {price} soʻm. Matnni bepul oʻqiysiz va kerak boʻlsa boshqasini yozdirasiz; pul faqat yozib olish uchun toʻlanadi.",
      },
      {
        question: "Qoʻshiq Yangi yil haqida ekanini qayerdan bilasiz?",
        answer:
          "Izohdan. Shu sahifadan boshlasangiz, izohga «Yangi yil» soʻzi oʻzi yoziladi — uni qoldirib, yoniga bir-ikki tilak qoʻshing.",
      },
      {
        question: "Qoʻshiqni oldindan tayyorlab qoʻysa boʻladimi?",
        answer:
          "Ha. Qoʻshiq tayyor boʻlgach, «Qoʻshiqlarim» boʻlimida saqlanadi — 31-dekabr kechasi faqat yuborish qoladi.",
      },
    ],
  },

  ru: {
    navLabel: "Песня на Новый год",
    teaser: "Новогоднее поздравление с именем",
    title: "Новогодняя песня-поздравление с именем · Bayram",
    description:
      "Новогодняя песня с именем близкого человека. Текст — бесплатно, запись — {price} сум. На узбекском, русском или английском.",
    serviceName: "Новогодняя песня-поздравление с именем",
    eyebrow: "Подарок на Новый год",
    h1: "Новогодняя песня-поздравление с именем",
    noteSeed: "Новый год.",
    lead: "В этом году поздравьте не картинкой из общего чата, а песней, в которой звучит имя близкого человека.",
    intro: [
      "В новогоднюю ночь телефоны забиты одинаковыми поздравлениями: те же открытки, те же стихи, те же видео, которые пересылают из чата в чат. На этом фоне песня, написанная для одного человека, звучит совсем иначе. В ней — его имя, то, чем запомнился уходящий год, и ваши пожелания на следующий.",
      "Bayram пишет такую песню по вашим словам. Вы указываете имя и пару фраз о человеке: что изменилось за год, чего он добился, чего вы ему желаете. Текст появляется на экране, и вы бесплатно читаете каждое слово до записи. Не понравился — попросите другой вариант.",
      "Готовую песню можно включить за новогодним столом, отправить в Telegram или скачать в MP3. Особенно она к месту, если близкий встречает Новый год далеко — в другом городе или в другой стране: расстояние не сократится, но голос дома до него дойдёт.",
    ],
    sections: [
      {
        heading: "Кому подарить новогоднюю песню",
        items: [
          {
            title: "Маме и папе",
            body: "Спасибо за год заботы и пожелание здоровья. Родителям хорошо подходит узбекская эстрада или народный мотив.",
            link: "mum",
          },
          {
            title: "Мужу или жене",
            body: "О годе, прожитом вместе, о том, что радовало, и о планах на следующий — акустической балладой или дуэтом.",
          },
          {
            title: "Детям",
            body: "Весёлая песня про ёлку, Деда Мороза и подарки. Ребёнок услышит своё имя и попросит поставить ещё раз.",
          },
          {
            title: "Тем, кто далеко",
            body: "Брату или сестре, которые работают в России, Корее или другом городе, — песня о доме, семье и о том, как их ждут.",
          },
          {
            title: "Коллегам и друзьям",
            body: "С юмором: смешные случаи за год, общие проекты, офисные привычки.",
          },
        ],
      },
      {
        heading: "Что написать о человеке",
        paragraphs: [
          "Насколько личной получится песня, зависит от пары ваших фраз. Если начать с этой страницы, в комментарии уже будет написано «Новый год» — не стирайте: только так мы узнаем, к какому празднику песня. Добавьте рядом одну-две конкретные детали: «в этом году получил права», «каждое утро заваривает всем чай», «желаю в новом году переехать в свою квартиру».",
          "Конкретика работает лучше, чем «счастья и удачи»: человек, который слушает песню, узнаёт в ней себя.",
        ],
      },
    ],
    how: [
      {
        title: "Имя и комментарий",
        body: "Напишите, для кого песня, и пару фраз о нём. Слова «Новый год» в комментарии оставьте.",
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
      "Для Нового года хороши весёлые стили: танцевальная электроника, поп или узбекская эстрада. Для ностальгии — ретро-эстрада.",
    faq: [
      {
        question: "Сколько стоит новогодняя песня?",
        answer:
          "Одна песня — {price} сум. Текст вы читаете бесплатно и при желании просите другой вариант; платите только за запись.",
      },
      {
        question: "Как вы узнаете, что песня новогодняя?",
        answer:
          "Из комментария. Если начать с этой страницы, слова «Новый год» появятся в нём сами — оставьте их и добавьте пару пожеланий.",
      },
      {
        question: "Можно ли подготовить песню заранее?",
        answer:
          "Да. Готовая песня хранится в разделе «Мои песни» — 31 декабря останется только отправить её.",
      },
    ],
  },
};
