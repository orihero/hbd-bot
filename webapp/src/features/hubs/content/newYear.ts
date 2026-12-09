/**
 * Yangi yil — the most urgent hub: its search peak is 31 December (SEO_AND_LLM_SEO_RESEARCH
 * §3.4, §6.1 row 1). uz + ru. The occasion is the generic `holiday`, so the hub seeds the
 * wizard's note with the day's name (`noteSeed`) — the lyrics only know it is New Year from
 * there — and the copy asks the reader to keep it.
 *
 * KEYWORD_RESEARCH_2026-12 §3.5–§3.6 (the 2026 window closes 31 December): the uz page leads
 * with `Yangi yil qoʻshiqlari 2027` (never the bare `yangi yil tabrigi`, which the presidential
 * address owns, §6.1) and carries the recipient greetings; the ru page carries the Дед Мороз
 * searches as a section, not its title — the lyrics take Дед Мороз only if the reader asks for
 * him in the note, and no voice imitates him (§3.6 fallback). `2027` only, never `2026`
 * (§6.2 "Year stamps"); swap it for `2028` next November. The song itself never sings a year
 * (the lyric rules forbid dates), so the copy promises none.
 */
import type { Language } from "@/i18n";

import type { HubCopy } from "../types";

export const NEW_YEAR: Partial<Record<Language, HubCopy>> = {
  uz_latn: {
    navLabel: "Yangi yil qoʻshigʻi",
    teaser: "Ismi kuylangan Yangi yil tabrigi",
    title: "Yangi yil qoʻshiqlari 2027 — ismi bilan tabrik · Bayram",
    description:
      "Yangi yil qoʻshiqlari 2027: yaqiningiz ismi kuylangan tabrik — onaga, sevgilingizga, farzandingizga. Matnni bepul koʻrasiz, yozib olish {price} soʻm.",
    serviceName: "Yangi yil tabrik qoʻshigʻi ismi bilan",
    eyebrow: "Yangi yil sovgʻasi",
    h1: "Yangi yil qoʻshigʻi 2027 — yaqiningiz ismi bilan",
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
            title: "Onamga va dadamga",
            body: "Bir yil davomidagi gʻamxoʻrligi uchun rahmat va sogʻlik tilagi. Ota-onaga Oʻzbek estradasi yoki xalq ohangi yaxshi mos keladi.",
            link: "mum",
          },
          {
            title: "Turmush oʻrtogʻimga",
            body: "Birga oʻtgan yil, birga koʻrgan quvonchlar va kelgusi yilga rejalaringiz haqida — akustik ballada yoki duet ovozida.",
          },
          {
            title: "Sevgilimga",
            body: "Birga kutib olayotgan Yangi yil, faqat ikkalangiz tushunadigan hazillar va kelgusi yilga orzularingiz haqida — pop yoki akustik ballada uslubida.",
            link: "sweetheart",
          },
          {
            title: "Farzandimga",
            body: "Archa, Qorbobo va sovgʻalar haqida quvnoq qoʻshiq. Bola oʻz ismini qoʻshiqda eshitib, uni yana qoʻyib berishni soʻraydi.",
          },
          {
            title: "Uzoqdagi yaqinlarimga",
            body: "Rossiyada, Koreyada yoki boshqa shaharda ishlayotgan aka-ukangiz, opa-singlingiz uchun — uyni, oilani va qaytib kelishini kutayotganingizni eslatadigan qoʻshiq.",
          },
          {
            title: "Hamkasb va doʻstlarimga",
            body: "Hazil aralash qoʻshiq: yil davomidagi kulgili voqealar, umumiy loyihalar, ofisdagi odatlar.",
          },
        ],
      },
      {
        heading: "Yangi yil tabriklari 2027: sevgilimga, onamga, dadamga",
        paragraphs: [
          "Tabrik soʻzlari kerak boʻlsa, quyidagilardan birini oling yoki oʻzingiznikini yozing. Yoqqanini izohga qoʻshing: qoʻshiq matni shu soʻzlar asosida yoziladi, uni koʻrish esa bepul.",
        ],
        items: [
          {
            title: "Sevgilimga tabriklar",
            body: "«Yangi yilni sen bilan kutib olayotganimdan baxtliman.» «Oʻtgan yilning har bir kuni sen bilan chiroyli boʻldi — yangi yiling muborak!» «2027-yil ikkalamizning orzularimizni roʻyobga chiqarsin.» «Yangi yilda ham kulgingni har kuni eshitay.»",
          },
          {
            title: "Onamga tabriklar",
            body: "«Onajon, Yangi yilingiz muborak boʻlsin!» «Dasturxoningiz doim toʻkin, uyingiz farzandlaringiz bilan gavjum boʻlsin.» «Oyijon, har bir yilim sizning gʻamxoʻrligingiz bilan boshlanadi.» «Yangi yilda sogʻ-salomat boʻling — biz uchun eng katta sovgʻa shu.»",
          },
          {
            title: "Dadamga tabriklar",
            body: "«Dadajon, Yangi yilingiz bilan!» «Yangi yilda sizga sogʻlik, kuch-quvvat va xotirjamlik tilayman.» «Oilamizning tayanchi boʻlganingiz uchun rahmat.» «2027-yil siz uchun omadli kelsin, dadajonim.»",
          },
          {
            title: "Farzandimga tabriklar",
            body: "«Qizim, Yangi yiling muborak! Qorbobo sen kutgan sovgʻani olib kelsin.» «Oʻgʻlim, yangi yilda yangi doʻstlar, yangi kitoblar va koʻp kulgi tilayman!» «Bolajonim, archangdagi chiroqlar kabi yil boʻyi charaqlab yur.»",
          },
        ],
      },
      {
        heading: "Yangi yil qoʻshiqlari: bolalar uchun ham",
        paragraphs: [
          "Internetda «yangi yil qoshiq» deb qidirsangiz, bolalikdan tanish qoʻshiqlar chiqadi: archa atrofida aytiladigan, bogʻcha va maktabdagi Yangi yil ertaligida yangraydigan qoʻshiqlar. Ular hammaga tanish — lekin birortasida farzandingizning ismi yoʻq.",
          "Bolaga atalgan Yangi yil qoʻshigʻida esa uning ismi kuylanadi, izohga yozsangiz — sevimli oʻyinchogʻi va Qorbobodan kutayotgan sovgʻasi ham. Qoʻshiq MP3 fayl boʻlib keladi: uni uyda archa yonida qoʻyib berasiz yoki buvisi bilan bobosiga Telegramda yuborasiz.",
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
        question: "Yangi yil qoʻshigʻini qachongacha buyurtma qilsa boʻladi?",
        answer:
          "Istalgan kuni: qoʻshiq toʻlovdan soʻng darhol yozila boshlaydi. Lekin 31-dekabrga qoldirmang — oldindan tayyorlangan qoʻshiq «Qoʻshiqlarim» boʻlimida saqlanadi va Yangi yil kechasi faqat yuborish qoladi.",
      },
      {
        question: "Bolaga atab, ismi bilan Yangi yil qoʻshigʻi yozdirsa boʻladimi?",
        answer:
          "Ha. Ism maydoniga bolaning ismini, izohga uning sevimli oʻyinchogʻi, multfilmi yoki Qorbobodan nima soʻragani haqida yozing. Bolalarga pop yoki raqs elektronikasi uslubi quvnoq chiqadi.",
      },
      {
        question: "Qoʻshiqni MP3 qilib olsa boʻladimi?",
        answer: "Ha. Tayyor qoʻshiqni MP3 fayl qilib yuklab olasiz, Telegramda yuborasiz yoki havola orqali ulashasiz.",
      },
    ],
  },

  ru: {
    navLabel: "Песня на Новый год",
    teaser: "Новогоднее поздравление с именем",
    title: "Новогодняя песня с именем — поздравление 2027 · Bayram",
    description:
      "Поздравление с Новым годом 2027 — песня с именем близкого: маме, мужу, ребёнку. Текст — бесплатно, запись — {price} сум. На узбекском, русском или английском.",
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
        heading: "Именное поздравление от Деда Мороза — песней",
        paragraphs: [
          "На Новый год многие ищут именное поздравление от Деда Мороза: чтобы ребёнок услышал своё имя и понял, что его ждут. Песня может стать таким поздравлением. Напишите в комментарии, чего малыш ждёт от Деда Мороза, чем отличился за год и за что его хвалят, — эти детали войдут в текст. Хотите песню, в которой Дед Мороз поздравляет ребёнка по имени, — так и напишите.",
          "Голос Деда Мороза мы не изображаем: поёт женский, мужской голос или дуэт. Текст вы прочитаете до записи — если Деда Мороза в нём меньше, чем хотелось, попросите другой вариант.",
        ],
        items: [
          {
            title: "Детям",
            body: "Весёлая песня про ёлку, Деда Мороза и подарки — с именем ребёнка. Он услышит своё имя и попросит поставить ещё раз.",
          },
          {
            title: "Внукам от бабушки и дедушки",
            body: "С именем внука или внучки, любимой игрушкой и пожеланиями от бабушки с дедушкой — песня, которую запомнят надолго.",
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
        question: "Можно ли сделать именное поздравление ребёнку от Деда Мороза?",
        answer:
          "Можно сделать песню с именем ребёнка, в которой его поздравляет Дед Мороз: напишите об этом в комментарии и проверьте текст до записи. Голос Деда Мороза мы не изображаем — поёт женский, мужской голос или дуэт.",
      },
      {
        question: "Успеете до 31 декабря?",
        answer:
          "Запись начинается сразу после оплаты, за ходом можно следить на странице. Но не откладывайте на последний вечер: подготовьте песню заранее — она сохранится в разделе «Мои песни», и 31 декабря останется только отправить её.",
      },
    ],
  },
};
