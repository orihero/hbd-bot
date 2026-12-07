/**
 * Tugʻilgan kun — the year-round base demand and the largest keyword cluster
 * (SEO_AND_LLM_SEO_RESEARCH §3.3, §6.1 row 2). The only hub in all four languages: uz-Cyrl
 * has it in wave 1 (§5.3), en in wave 2. The recipients are H3s inside the page rather than
 * pages of their own (§6.1 "Recipient sections inside hubs"), led by kinship terms (§4.4).
 *
 * §3.2: the canonical `tugʻilgan kun` in the title and H1, the apostrophe-free forms people
 * also type (`tugilgan kun`, `qoshiq`; in Cyrillic `тугилган кун`, `кушик`) once, inside a quoted
 * search phrase in the body — never as a bare misspelling, and never in an FAQ question, which
 * the FAQPage JSON-LD quotes verbatim.
 *
 * KEYWORD_RESEARCH_2026-12 §3.7–§3.10: the recipient items open with the vocative people type
 * (`tugʻilgan kuning bilan, qizim`), with Sevgilimga, Jiyanimga and (uz-Cyrl) Неварамга added;
 * a block of original greeting lines for the free-text intent, ending in "make it a song";
 * the ru page carries the name-greeting cluster and a two-sentence Uzbek-language section that
 * links to /ru/pesnya-na-uzbekskom, which owns those phrases (§4 W3, §6.2).
 *
 * Recipients with a page of their own (§6.2): the item stays short and links there, and the
 * page owns the phrase — the mother page `onajonim…` / `песня маме от дочери`, the father page
 * `dadajonim` / `песня папе от дочери`, /sevgilimga `tugʻilgan kuning bilan, sevgilim`. The uz-Cyrl `Онамга` item holds `онажоним, туғилган
 * кунингиз билан` only until /uz-cyrl/onamga ships (§4 W11).
 * Uz-Cyrl stays correctly spelt outside the description and first paragraph (§3.3 fallback).
 * No item or line promises a romantic song: the lyric rules forbid romance, so the partner
 * items ask for warm, specific details instead.
 */
import type { Language } from "@/i18n";

import type { HubCopy } from "../types";

export const BIRTHDAY: Partial<Record<Language, HubCopy>> = {
  uz_latn: {
    navLabel: "Tugʻilgan kun qoʻshigʻi",
    teaser: "Ismi kuylangan tabrik — onaga, dugonaga, farzandga",
    title: "Tugʻilgan kun tabrik qoʻshigʻi — ismi bilan, MP3 · Bayram",
    description:
      "Tugʻilgan kun tabrik qoʻshigʻi yaqiningiz ismi bilan: onaga, sevgilingizga, farzandingizga. MP3 qilib olasiz. Matn bepul, yozib olish {price} soʻm.",
    serviceName: "Tugʻilgan kun qoʻshigʻi ismi bilan",
    eyebrow: "Tugʻilgan kun sovgʻasi",
    h1: "Tugʻilgan kun qoʻshigʻi — ismi bilan, buyurtma asosida",
    lead: "Tabrik matni tez unutiladi. Oʻz ismi kuylangan qoʻshiq esa qayta-qayta tinglanadi.",
    intro: [
      "Tugʻilgan kunda hamma deyarli bir xil tabrik yuboradi: guldasta rasmi, internetdan olingan sheʼr, «tugilgan kun qoshiqlari» deb qidirsangiz chiqadigan, hamma eshitib boʻlgan tayyor qoʻshiqlar. Ularning birortasida tugʻilgan kun egasining ismi yoʻq. Bayram esa ismlarga maxsus qoʻshiq yozadi — faqat bitta odam uchun, uning ismi, odatlari va siz unga aytmoqchi boʻlgan gaplar bilan.",
      "Siz ism va u haqda bir-ikki ogʻiz gap yozasiz: nimani yaxshi koʻradi, qanday iboralari bor, bu yil nimaga erishdi, unga nima tilaysiz. Shu gaplar asosida qoʻshiq matni yoziladi va ekranga chiqadi. Har bir soʻzni yozib olishdan oldin bepul oʻqiysiz; yoqmasa, boshqa matn yozdirasiz.",
      "Ism siz yozganingizdek kuylanadi. Uyda uni «Dilnoza» emas, «Dilnozaxon» yoki «Oyijon» deb chaqirsangiz, shunday yozing — qoʻshiqda ham shunday eshitiladi. Tayyor qoʻshiqni tugʻilgan kun dasturxonida qoʻyib berasiz, Telegramda yuborasiz yoki MP3 qilib yuklab olasiz.",
    ],
    sections: [
      {
        heading: "Tugʻilgan kun qoʻshigʻini kimga atash mumkin",
        items: [
          {
            title: "Onamga",
            body: "«Oyijon, tugʻilgan kuningiz muborak!» Onaga eng yaxshi sovgʻa — unga rahmat aytadigan qoʻshiq. U qanday ovqat pishiradi, nimani takror-takror aytadi — shularni yozing.",
            link: "mum",
          },
          {
            title: "Dadamga",
            // `dadajonim` belongs to /dadamga now (KEYWORD_RESEARCH_2026-12 §6.2 "Father").
            body: "«Dadajon, tugʻilgan kuningiz muborak!» Dadangizning qoidalari, sevimli gaplari, oila uchun qilgan mehnati. Dadalarga Oʻzbek estradasi yoki retro estrada yaxshi mos keladi.",
            link: "dad",
          },
          {
            title: "Opamga va singlimga",
            body: "«Tugʻilgan kuning bilan, singlim!» Birga oʻtgan bolalik, umumiy sirlar va kulgili voqealar — opa-singilga quvnoq pop qoʻshiq.",
          },
          {
            title: "Akamga va ukamga",
            body: "«Tugʻilgan kuning bilan, ukajonim!» Hazil aralash, lekin samimiy: akangiz uchun rok yoki hip-hop, ukangiz uchun raqs qoʻshigʻi.",
          },
          {
            title: "Turmush oʻrtogʻimga",
            body: "«Tugʻilgan kuning bilan, jonim!» Birga oʻtgan yillar, oilangiz va unga minnatdorligingiz haqida — akustik ballada yoki duet ovozida.",
          },
          {
            title: "Sevgilimga",
            // /sevgilimga owns the vocative now (KEYWORD_RESEARCH_2026-12 §6.2 "Partner").
            body: "Qayerda tanishgansiz, uning qaysi odati sizni kuldiradi, unga nima tilaysiz — samimiy pop yoki akustik ballada.",
            link: "sweetheart",
          },
          {
            title: "Dugonamga va doʻstimga",
            body: "«Tugʻilgan kuning bilan, dugonajon!» Ichki hazillar, birga qilgan sayohatlar, faqat ikkalangiz tushunadigan gaplar.",
          },
          {
            title: "Qizimga va oʻgʻlimga",
            body: "«Tugʻilgan kuning bilan, qizim!» Sevimli oʻyinchogʻi, multfilmi, qiziq gaplari haqida quvnoq qoʻshiq. Oʻz ismini eshitgan bola uni qayta-qayta qoʻydiradi.",
          },
          {
            title: "Jiyanimga",
            body: "«Tugʻilgan kuning bilan, jiyanim!» Togʻa, amma yoki xoladan quvnoq qoʻshiq: jiyaningizning sevimli mashgʻuloti, oʻqishi va birinchi yutuqlari haqida.",
          },
        ],
      },
      {
        heading: "Tugʻilgan kun qoʻshiqlari — tayyorini emas, ismi bilan yangisini oling",
        paragraphs: [
          "Tugʻilgan kun dasturxonida koʻpincha taniqli xonandalarning hammaga tanish qoʻshiqlari yangraydi. Ular chiroyli, lekin birortasida tugʻilgan kun egasining ismi yoʻq — ularni har kim har kimga qoʻyib beradi.",
          "Ismi bilan yozilgan yangi qoʻshiq esa faqat unga tegishli. U sizga MP3 fayl boʻlib keladi: dasturxonda tanish qoʻshiqlar qatorida qoʻyib berasiz yoki Telegramda yuborasiz, u esa telefonida saqlab qoʻyadi.",
        ],
      },
      {
        heading: "Tugʻilgan kun tabriklari",
        paragraphs: [
          "Tabrik soʻzlari kerak boʻlsa, quyidagilardan birini oling. Bu tabrikni qoʻshiq qilib yuboring — matni bepul: yoqqan soʻzlarni izohga yozsangiz, qoʻshiq matni shular asosida yoziladi.",
        ],
        items: [
          {
            title: "Onaga",
            body: "«Oyijon, tugʻilgan kuningiz muborak! Sizga sogʻlik, uzoq umr va xotirjam kunlar tilayman.» «Uyimizning issiqligi — sizning mehringiz. Shu mehr hech qachon kamaymasin.» «Har bir yutugʻim ortida sizning sabr-toqatingiz turadi — rahmat.» «Bugun sizga eng chiroyli soʻzlarni aytgim keladi: siz borsiz — biz baxtlimiz.»",
          },
          {
            title: "Dadaga",
            body: "«Dadajon, tugʻilgan kuningiz muborak! Siz bizning tayanchimizsiz.» «Sizga mustahkam sogʻlik va har kuni yaxshi kayfiyat tilayman.» «Bolaligimdagi har bir saboqingiz uchun rahmat — endi ularni oʻz farzandlarimga oʻrgataman.» «Siz borsiz — oilamiz mustahkam.»",
          },
          {
            title: "Opa-singil va aka-ukaga",
            body: "«Tugʻilgan kuning bilan, singlim! Kulging hech qachon soʻnmasin.» «Akajon, har doim yonimda boʻlganingiz uchun rahmat. Tugʻilgan kuningiz muborak!» «Ukajonim, katta orzularing roʻyobga chiqsin.» «Opajon, siz menga ham opa, ham eng yaqin dugonasiz.»",
          },
          {
            title: "Sevgiliga yoki turmush oʻrtoqqa",
            body: "«Tugʻilgan kuning muborak! Sen bilan har bir kun quvonchga toʻla.» «Jonim, tugʻilgan kuning muborak! Bu yil ham birga kulaylik, birga orzu qilaylik.» «Hayotimga kirib kelganing uchun rahmat.»",
          },
          {
            title: "Doʻst va dugonaga",
            body: "«Dugonajon, tugʻilgan kuning bilan! Sirlarimizni faqat sen bilasan — shunday qolsin.» «Doʻstim, tugʻilgan kuning muborak! Omad senga doim kulib boqsin.» «Sen bilan oʻtgan har bir sayohat — eng yaxshi xotiralarim.»",
          },
          {
            title: "Farzandga",
            body: "«Tugʻilgan kuning bilan, qizim! Sen bizning quyoshimizsan.» «Oʻgʻlim, tugʻilgan kuning muborak! Orzu qilgan odamingga aylan.» «Bolajonim, har bir yangi yoshing yangi quvonch olib kelsin.»",
          },
        ],
      },
      {
        heading: "Qoʻshiq shaxsiy chiqishi uchun nima yozish kerak",
        paragraphs: [
          "Eng yaxshi qoʻshiqlar aniq tafsilotlardan chiqadi. «Hammani kuldiradi», «ertalab hammadan oldin turadi», «bu yil institutga kirdi» kabi bir-ikki gap «baxtli boʻl» degan umumiy tilakdan koʻra koʻproq ish beradi. Yoshini yozish shart emas: qoʻshiqda yosh ham, sana ham aytilmaydi.",
        ],
      },
    ],
    how: [
      {
        title: "Ism va izoh",
        body: "Tugʻilgan kun egasining ismini va u haqda bir-ikki ogʻiz gap yozing.",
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
      "Tugʻilgan kunga quvnoq uslublar — pop, Oʻzbek estradasi, raqs elektronikasi — yaxshi mos keladi; buvi va bobolar uchun xalq ohangi yoki shashmaqom.",
    faq: [
      {
        question: "Tugʻilgan kun qoʻshigʻi qancha turadi?",
        answer:
          "Bitta qoʻshiq {price} soʻm. Matnni bepul oʻqiysiz va kerak boʻlsa boshqasini yozdirasiz; pul faqat yozib olish uchun toʻlanadi.",
      },
      {
        question: "Tugʻilgan kun qoʻshigʻi qachon tayyor boʻladi?",
        answer:
          "Qoʻshiq toʻlovdan soʻng darhol yozila boshlaydi, jarayonni sahifada kuzatib turasiz; tayyor boʻlgach u Telegramga ham keladi.",
      },
      {
        question: "Ismni qanday yozish kerak?",
        answer:
          "Uyda qanday chaqirsangiz, shunday yozing: «Malika», «Malikaxon» yoki «Oyijon».",
      },
      {
        question: "Tugʻilgan kun qoʻshigʻini MP3 qilib olsa boʻladimi?",
        answer: "Ha. Tayyor qoʻshiqni MP3 fayl qilib yuklab olasiz, Telegramda yuborasiz yoki havola orqali ulashasiz.",
      },
      {
        question: "Sevgilimga tugʻilgan kun qoʻshigʻi qanday yoziladi?",
        answer:
          "Ism maydoniga uni qanday chaqirsangiz, shunday yozing, izohga esa ikki-uchta aniq tafsilot: qayerda tanishgansiz, uning qaysi gapi sizni kuldiradi, unga nima tilaysiz. Qoʻshiq samimiy va iliq chiqadi; matnni yozib olishdan oldin bepul oʻqiysiz.",
      },
      {
        question: "Tabrik matni oʻrniga qoʻshiq yuborsa boʻladimi?",
        answer:
          "Ha. Yoqqan tabrik soʻzlarini izohga yozing — qoʻshiq matni shular asosida yoziladi. Tayyor qoʻshiqni Telegramda oddiy xabar kabi yuborasiz.",
      },
    ],
  },

  uz_cyrl: {
    navLabel: "Туғилган кун қўшиғи",
    teaser: "Исми куйланган табрик — онага, дугонага, фарзандга",
    title: "Туғилган кун табриги — исми билан қўшиқ · Bayram",
    description:
      "«Тугилган кун табриги» излаяпсизми? Яқинингиз исми куйланган қўшиқ юборинг: онага, қизга, ўғилга, неварага. Матн бепул, ёзиб олиш {price} сўм.",
    serviceName: "Туғилган кун қўшиғи исми билан",
    eyebrow: "Туғилган кун совғаси",
    h1: "Туғилган кун қўшиғи — исми билан, буюртма асосида",
    lead: "Табрик матни тез унутилади. Ўз исми куйланган қўшиқ эса қайта-қайта тингланади.",
    intro: [
      "Туғилган кунда ҳамма деярли бир хил табрик юборади: гулдаста расми, интернетдан олинган шеър, «тугилган кун кушиклари» деб қидирсангиз чиқадиган, ҳамма эшитиб бўлган тайёр қўшиқлар. Уларнинг бирортасида туғилган кун эгасининг исми йўқ. Bayram эса исмларга махсус қўшиқ ёзади — фақат битта одам учун, унинг исми, одатлари ва сиз унга айтмоқчи бўлган гаплар билан.",
      "Сиз исм ва у ҳақда бир-икки оғиз гап ёзасиз: нимани яхши кўради, қандай иборалари бор, бу йил нимага эришди, унга нима тилайсиз. Шу гаплар асосида қўшиқ матни ёзилади ва экранга чиқади. Ҳар бир сўзни ёзиб олишдан олдин бепул ўқийсиз; ёқмаса, бошқа матн ёздирасиз.",
      "Исм сиз ёзганингиздек куйланади. Уйда уни «Дилноза» эмас, «Дилнозахон» ёки «Ойижон» деб чақирсангиз, шундай ёзинг — қўшиқда ҳам шундай эшитилади. Тайёр қўшиқни туғилган кун дастурхонида қўйиб берасиз, Телеграмда юборасиз ёки MP3 қилиб юклаб оласиз.",
    ],
    sections: [
      {
        heading: "Туғилган кун қўшиғини кимга аташ мумкин",
        items: [
          {
            title: "Онамга",
            body: "«Онажоним, туғилган кунингиз билан!» Онага энг яхши совға — унга раҳмат айтадиган қўшиқ. У қандай овқат пиширади, нимани такрор-такрор айтади — шуларни ёзинг.",
            link: "mum",
          },
          {
            title: "Дадамга",
            body: "«Дадажон, туғилган кунингиз муборак!» Дадангизнинг қоидалари, севимли гаплари, оила учун қилган меҳнати. Дадаларга Ўзбек эстрадаси ёки ретро эстрада яхши мос келади.",
          },
          {
            title: "Опамга ва синглимга",
            body: "«Туғилган кунинг билан, синглим!» Бирга ўтган болалик, умумий сирлар ва кулгили воқеалар — опа-сингилга қувноқ поп қўшиқ.",
          },
          {
            title: "Акамга ва укамга",
            body: "«Туғилган кунинг билан, укажоним!» Ҳазил аралаш, лекин самимий: акангиз учун рок ёки хип-хоп, укангиз учун рақс қўшиғи.",
          },
          {
            title: "Аёлимга ёки эримга",
            body: "Бирга ўтган йиллар, оилангиз ва унга миннатдорлигингиз ҳақида — акустик баллада ёки дуэт овозида.",
          },
          {
            title: "Дугонамга ва дўстимга",
            body: "Ички ҳазиллар, бирга қилган саёҳатлар, фақат иккалангиз тушунадиган гаплар.",
          },
          {
            title: "Қизимга",
            body: "«Туғилган кунинг билан, қизим!» Севимли ўйинчоғи, мультфильми ва қизиқ гаплари ҳақида қувноқ қўшиқ. Ўз исмини эшитган қизингиз уни қайта-қайта қўйдиради.",
          },
          {
            title: "Ўғлимга",
            body: "«Туғилган кунинг билан, ўғлим!» Севимли машғулоти, ўйинлари ва биринчи ютуқлари ҳақида — поп ёки рақс услубида.",
          },
          {
            title: "Неварамга",
            body: "«Туғилган кунинг билан, неварам!» Буви ва бобонинг тилаклари, неваранинг исми ва севимли машғулотлари — халқ оҳанги ёки Ўзбек эстрадасида. Бундай қўшиқни невара катта бўлгач ҳам эслайди.",
          },
        ],
      },
      {
        heading: "Туғилган кун табриги аёл кишига ва эркак кишига",
        paragraphs: [
          "Ҳамкасб, раҳбар ёки қўшнини табриклаганда ҳурмат билан, «сиз» деб мурожаат қиласиз. Қуйидаги сўзлардан бирини изоҳга ёзинг — қўшиқ матни шулар асосида ёзилади. Жамоа номидан битта қўшиқ ҳамкасбга энг эсда қоладиган совға бўлади.",
        ],
        items: [
          {
            title: "Аёл ҳамкасбга",
            body: "«Ҳурматли Нигора опа, туғилган кунингиз муборак! Жамоамизнинг қувончи бўлганингиз учун раҳмат.»",
          },
          {
            title: "Эркак ҳамкасбга",
            body: "«Ҳурматли Фаррух ака, туғилган кунингиз билан! Ишларингизда омад, оилангизга тинчлик тилаймиз.»",
          },
          {
            title: "Раҳбарга",
            body: "«Ҳурматли раҳбаримиз, туғилган кунингиз муборак бўлсин! Сабрингиз ва йўл-йўриғингиз учун бутун жамоа номидан раҳмат.»",
          },
          {
            title: "Қўшни ва танишларга",
            body: "«Туғилган кунингиз муборак бўлсин! Сизга соғлик, хотиржамлик ва узоқ умр тилаймиз.»",
          },
        ],
      },
      {
        heading: "Қўшиқ шахсий чиқиши учун нима ёзиш керак",
        paragraphs: [
          "Энг яхши қўшиқлар аниқ тафсилотлардан чиқади. «Ҳаммани кулдиради», «эрталаб ҳаммадан олдин туради», «бу йил институтга кирди» каби бир-икки гап «бахтли бўл» деган умумий тилакдан кўра кўпроқ иш беради. Ёшини ёзиш шарт эмас: қўшиқда ёш ҳам, сана ҳам айтилмайди.",
        ],
      },
    ],
    how: [
      {
        title: "Исм ва изоҳ",
        body: "Туғилган кун эгасининг исмини ва у ҳақда бир-икки оғиз гап ёзинг.",
      },
      {
        title: "Услуб ва овоз",
        body: "Ўн хил услубдан бирини ва аёл, эркак ёки дуэт овозини танлайсиз.",
      },
      {
        title: "Сўзларни ўқинг, кейин ёзиб оламиз",
        body: "Матнни бепул кўрасиз. Тўловдан сўнг қўшиқ ёзиб олинади ва Телеграмга ҳам келади.",
      },
    ],
    genresLine:
      "Туғилган кунга қувноқ услублар — поп, Ўзбек эстрадаси, рақс электроникаси — яхши мос келади; буви ва боболар учун халқ оҳанги ёки шашмақом.",
    faq: [
      {
        question: "Туғилган кун қўшиғи қанча туради?",
        answer:
          "Битта қўшиқ {price} сўм. Матнни бепул ўқийсиз ва керак бўлса бошқасини ёздирасиз; пул фақат ёзиб олиш учун тўланади.",
      },
      {
        question: "Туғилган кун қўшиғи қачон тайёр бўлади?",
        answer:
          "Қўшиқ тўловдан сўнг дарҳол ёзила бошлайди, жараённи саҳифада кузатиб турасиз; тайёр бўлгач у Телеграмга ҳам келади.",
      },
      {
        question: "Исмни қандай ёзиш керак?",
        answer:
          "Уйда қандай чақирсангиз, шундай ёзинг: «Малика», «Маликахон» ёки «Ойижон».",
      },
      {
        question: "Туғилган кун қўшиғини MP3 қилиб юборса бўладими?",
        answer: "Ҳа. Тайёр қўшиқни MP3 файл қилиб юклаб оласиз ва Телеграмда юборасиз ёки ҳавола орқали улашасиз.",
      },
      {
        question: "Исмига туғилган кун табриги қандай ёзилади?",
        answer:
          "Исм майдонига уни уйда қандай чақирсангиз, шундай ёзинг, изоҳга эса бир-икки аниқ тафсилот: нимани яхши кўради, бу йил нимага эришди. Табрик матни шу гаплар асосида ёзилади ва уни ёзиб олишдан олдин бепул ўқийсиз.",
      },
    ],
  },

  ru: {
    navLabel: "Песня на день рождения",
    teaser: "Поздравление, в котором звучит имя",
    title: "Песня на день рождения на заказ — с именем · Bayram",
    description:
      "Песня на день рождения на заказ с именем: маме, брату, подруге, бабушке. Текст — бесплатно, запись — {price} сум. На узбекском, русском или английском.",
    serviceName: "Песня на день рождения с именем на заказ",
    eyebrow: "Подарок на день рождения",
    h1: "Песня на день рождения с именем",
    lead: "Открытку пролистают. Песню со своим именем переслушивают снова и снова.",
    intro: [
      "На день рождения обычно присылают одно и то же: букет с картинки, стихи из интернета, готовую песню, которую слышали все. Имени именинника нет ни в одном из этих поздравлений. Bayram пишет песню на день рождения на заказ — для одного человека, с его именем, привычками и вашими словами.",
      "Вы пишете имя и пару фраз о человеке: что он любит, какие у него словечки, чего он добился за год, чего вы ему желаете. По ним пишется текст песни, и он сразу появляется на экране. Каждое слово вы читаете бесплатно, до записи; не понравился текст — попросите другой.",
      "Имя споют так, как вы его напишете. Если дома именинницу зовут не «Дильноза», а «Дилька» или «Дилнозахон», так и напишите. Готовую песню можно включить за праздничным столом, отправить в Telegram или скачать в MP3.",
    ],
    sections: [
      {
        heading: "Кому подарить песню на день рождения",
        items: [
          {
            title: "Маме",
            body: "Песня-благодарность с маминым именем: что она готовит и какие слова повторяет каждый день.",
            link: "mum",
          },
          {
            title: "Папе",
            body: "Его правила, любимые фразы, всё, что он делает для семьи. Папам обычно по душе узбекская эстрада или ретро-эстрада.",
            link: "dad",
          },
          {
            title: "Сестре",
            body: "Общее детство, секреты и смешные истории — весёлая поп-песня для сестры.",
          },
          {
            title: "Брату (от сестры)",
            body: "Детские проделки, общие секреты и то, как он всегда за вас заступался, — с юмором, в стиле рока или хип-хопа.",
          },
          {
            title: "Подруге",
            body: "Шутки, понятные только вам двоим, совместные поездки, её коронные фразы.",
          },
          {
            title: "Мужу",
            body: "О годах вместе, о семье и о том, за что вы ему благодарны, — акустической балладой или дуэтом.",
            link: "husband",
          },
          {
            title: "Жене",
            body: "О доме, который она держит, о детях и о том, за что вы ей благодарны, — поп-песней или дуэтом.",
            link: "wife",
          },
          {
            title: "Девушке или парню",
            body: "Где вы познакомились, что вас смешит, чего вы желаете, — тёплая поп-песня или акустическая баллада.",
          },
          {
            title: "Дочери или сыну",
            body: "Весёлая песня про любимую игрушку, мультфильм и смешные словечки. Ребёнок услышит своё имя и попросит включить ещё раз.",
          },
          {
            title: "Бабушке",
            body: "Её любимые поговорки, угощения и истории из молодости — народным мотивом или шашмакомом. Такую песню слушает вся семья.",
          },
          {
            title: "Внучке от бабушки и дедушки",
            body: "Весёлая песня с именем внучки, её любимой игрушкой и пожеланиями от бабушки с дедушкой.",
          },
          {
            title: "Коллеге или другу",
            body: "С юмором: рабочие истории, общие привычки, то, за что его ценят в команде.",
          },
        ],
      },
      {
        heading: "Именное музыкальное поздравление с днём рождения — по имени",
        paragraphs: [
          "Поздравление с днём рождения по имени чаще всего ищут в видео: готовые ролики, где имя вставлено в общий для всех текст или прочитано диктором. Именное поздравление от Bayram устроено иначе: имя поют в песне, написанной для одного человека, — вместе с его привычками, словечками и вашими пожеланиями. Такое музыкальное поздравление отправляют в Telegram или скачивают в MP3.",
        ],
      },
      {
        heading: "Песня с днём рождения на узбекском языке",
        // Shrunk to two sentences and a link now that /ru/pesnya-na-uzbekskom owns the phrase
        // (KEYWORD_RESEARCH_2026-12 §6.2 "Uzbek-language RU page").
        paragraphs: [
          "Язык песни выбирается отдельно от языка сайта: страницу можно читать по-русски, а песню заказать на узбекском, латиницей или кириллицей. Как заказать её, не зная узбекского, и кому её дарят — на отдельной странице.",
        ],
        more: { label: "Песня на узбекском языке", link: "uzbekSong" },
      },
      {
        heading: "Что написать, чтобы песня получилась личной",
        paragraphs: [
          "Лучшие песни получаются из конкретных деталей. «Всегда всех смешит», «встаёт раньше всех», «в этом году поступил в институт» работают лучше, чем «счастья и здоровья». Возраст писать не нужно: в песне не называют ни возраст, ни дату.",
          "Песня до слёз получается не из громких слов, а из настоящих воспоминаний — их и пишите в комментарии.",
        ],
      },
    ],
    how: [
      {
        title: "Имя и пара фраз",
        body: "Напишите имя именинника и пару фраз о нём.",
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
      "Для дня рождения хороши весёлые стили — поп, узбекская эстрада, танцевальная электроника; для бабушек и дедушек — народный мотив или шашмаком.",
    faq: [
      {
        question: "Сколько стоит заказать песню на день рождения?",
        answer:
          "Одна песня — {price} сум. Текст вы читаете бесплатно и при желании просите другой вариант; платите только за запись.",
      },
      {
        question: "Когда будет готова песня?",
        answer:
          "Запись начинается сразу после оплаты, за ходом можно следить на странице; готовая песня придёт и в Telegram.",
      },
      {
        question: "Как написать имя?",
        answer:
          "Так, как его зовут дома: «Малика», «Маликахон» или «Мамуля». Как имя написано, так его и споют.",
      },
      {
        question: "Можно ли песню на день рождения на узбекском языке?",
        answer:
          "Да. Выберите узбекский язык песни — текст будет латиницей или кириллицей, на ваш выбор; язык сайта при этом может остаться русским.",
      },
      {
        question: "Можно ли создать песню на день рождения с помощью ИИ?",
        answer:
          "Да, Bayram так и работает: текст и музыку по вашим словам создаёт искусственный интеллект. Сначала вы бесплатно читаете текст и при желании просите другой; платите только за запись.",
      },
    ],
  },

  en: {
    navLabel: "Birthday song",
    teaser: "A birthday song with their name in it",
    title: "Personalized birthday song with their name · Bayram",
    description:
      "A personalized birthday song with their name in it — for your mom, a sister, a friend, your child. Read the lyrics free; the recording is {price} UZS.",
    serviceName: "Custom birthday song with a name",
    eyebrow: "A birthday gift",
    h1: "A personalized birthday song with their name — made to order",
    lead: "A card gets scrolled past. A song with their own name in it gets played again and again.",
    intro: [
      "Most birthday wishes look the same: a picture of flowers, a poem from the internet, a song everyone has heard. None of them has the birthday person's name in it. Bayram writes a song for one person — with their name, their habits and the things you want to tell them.",
      "You type the name and a few lines about them: what they love, the phrases they always say, what they achieved this year, what you wish them. The lyrics are written from that and appear on screen. You read every word for free before anything is recorded, and if you don't like them, you ask for another version.",
      "The name is sung the way you write it, so write what the family calls them. The finished song plays at the party, goes out on Telegram or downloads as an MP3.",
    ],
    sections: [
      {
        heading: "Who a birthday song is for",
        items: [
          {
            title: "Mom",
            body: "A thank-you song: the dishes she cooks, the things she says every day.",
            link: "mum",
          },
          {
            title: "Dad",
            body: "His rules, his favourite sayings, everything he does for the family. Uzbek pop or retro estrada suits most dads.",
          },
          {
            title: "A sister or brother",
            body: "Shared childhood, old secrets and funny stories, as an upbeat pop song.",
          },
          {
            title: "Your husband or wife",
            body: "The years together, your family, what you are grateful for — as an acoustic ballad or a duet.",
          },
          {
            title: "A friend",
            body: "The jokes only the two of you get, the trips you took, their signature lines.",
          },
          {
            title: "Your child",
            body: "A cheerful, kid-style song about a favourite toy or cartoon. Children ask to hear their own name again and again.",
          },
        ],
      },
      {
        heading: "Happy birthday in Uzbek — a song with their name",
        paragraphs: [
          "In Uzbek, “happy birthday” is “Tugʻilgan kuning bilan!” — or, more politely, to someone older, “Tugʻilgan kuningiz bilan!”. In Cyrillic script the same words are “Туғилган кунинг билан!” and “Туғилган кунингиз билан!”.",
          "If the birthday person speaks Uzbek, order the song in Uzbek: the song's language is chosen separately from the site's, and the lyrics can be in Latin or Cyrillic script. Uzbek pop, Uzbek folk and shashmaqom suit an Uzbek song.",
        ],
      },
      {
        heading: "What to write about them",
        paragraphs: [
          "The best songs come from specifics. “Makes everyone laugh”, “always up first” or “started university this year” works better than “be happy”. You don't need to give their age: the song never mentions an age or a date.",
        ],
      },
    ],
    how: [
      {
        title: "The name and a few lines",
        body: "Type the birthday person's name and a few lines about them.",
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
      "Upbeat styles suit a birthday — pop, Uzbek pop, dance; for grandparents, Uzbek folk or shashmaqom.",
    faq: [
      {
        question: "How much does a birthday song cost?",
        answer:
          "One song is {price} UZS. You read the lyrics for free and can ask for another version; you pay only for the recording.",
      },
      {
        question: "When is the song ready?",
        answer:
          "Recording starts as soon as you pay; you can follow it on the page, and the finished song is also sent to you on Telegram.",
      },
      {
        question: "Is it free?",
        answer:
          "Reading the lyrics is free, and you can ask for another version. You pay only for the recorded song: {price} UZS.",
      },
      {
        question: "Can I download it as an MP3?",
        answer: "Yes. Download the finished song as an MP3, send it on Telegram or share a link.",
      },
    ],
  },
};
