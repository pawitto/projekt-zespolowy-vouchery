// Katalog WWW. Oferty i zakup ida przez API VoucherHub (backend FastAPI).
// Gdy API nie odpowiada, strona przechodzi na dane demonstracyjne.
// Adres API: domyslnie http://127.0.0.1:8000, mozna zmienic parametrem ?api=https://adres-api
const API_URL = (new URLSearchParams(location.search).get("api") || "http://127.0.0.1:8000").replace(/\/$/, "");

class SklepVoucherow {
    constructor() {
        this.oferty = [
            { id: 1, partner: "A", partnerNazwa: "Masaże", nazwa: "Masaż relaksacyjny", cena: 180, limitUzyc: 1, kody: 1, opis: "Jedna realizacja, ważność 90 dni." },
            { id: 2, partner: "B", partnerNazwa: "Fitness", nazwa: "Karnet 10 wejść", cena: 220, limitUzyc: 10, kody: 1, opis: "Jeden kod z limitem dziesięciu wejść." },
            { id: 3, partner: "C", partnerNazwa: "Hotel", nazwa: "Weekendowy nocleg", cena: 540, limitUzyc: 1, kody: 1, opis: "Voucher na usługę hotelową." },
            { id: 4, partner: "pakiet", partnerNazwa: "Pakiet A/B/C", nazwa: "Pobyt + masaż + trening", cena: 800, limitUzyc: 1, kody: 3, opis: "Jedna transakcja, trzy osobne kody." }
        ];
        this.trybApi = false;
        this.wybranaOferta = null;
        this.numerZakupu = 0;
        this.listaOfert = document.getElementById("listaOfert");
        this.filtrPartnera = document.getElementById("filtrPartnera");
        this.formularzZakupu = document.getElementById("formularzZakupu");
        this.filtrPartnera.addEventListener("change", () => this.pokazOferty());
        this.formularzZakupu.addEventListener("submit", (zdarzenie) => this.potwierdzZakup(zdarzenie));
        document.getElementById("anulujZakup").addEventListener("click", () => this.wrocDoOfert());
        document.getElementById("nowyZakup").addEventListener("click", () => this.wrocDoOfert());
        this.pokazOferty();
        this.wczytajOfertyZApi();
    }

    async wczytajOfertyZApi() {
        try {
            const odpowiedz = await fetch(`${API_URL}/api/v1/offers`, { headers: { Accept: "application/json" } });
            if (!odpowiedz.ok) throw new Error(`HTTP ${odpowiedz.status}`);
            const dane = await odpowiedz.json();
            this.oferty = dane.map((o) => ({
                id: o.id,
                partner: String(o.partner.id),
                partnerNazwa: o.partner.name,
                nazwa: o.name,
                cena: Number(o.price),
                kody: 1,
                opis: `${o.description} Ważność ${o.validity_days} dni.`
            }));
            this.trybApi = true;
            this.ustawFiltrPartnerow();
            this.pokazOferty();
            console.info(`VoucherHub: oferty z API (${API_URL}), liczba: ${this.oferty.length}`);
        } catch (blad) {
            console.warn(`VoucherHub: API niedostępne (${API_URL}), zostają dane demonstracyjne.`, blad);
        }
    }

    ustawFiltrPartnerow() {
        const partnerzy = new Map(this.oferty.map((o) => [o.partner, o.partnerNazwa]));
        this.filtrPartnera.replaceChildren(new Option("Wszyscy", "wszyscy"));
        partnerzy.forEach((nazwa, id) => this.filtrPartnera.append(new Option(nazwa, id)));
    }

    pokazOferty() {
        const filtr = this.filtrPartnera.value;
        this.listaOfert.replaceChildren();
        this.oferty.filter((oferta) => filtr === "wszyscy" || oferta.partner === filtr)
            .forEach((oferta) => {
                const karta = document.createElement("article");
                karta.className = "karta";
                const partner = document.createElement("p");
                partner.className = "partner";
                partner.textContent = oferta.partnerNazwa;
                const nazwa = document.createElement("h3");
                nazwa.textContent = oferta.nazwa;
                const opis = document.createElement("p");
                opis.className = "szczegoly";
                opis.textContent = oferta.opis;
                const cena = document.createElement("p");
                cena.className = "cena";
                cena.textContent = `${oferta.cena} zł`;
                const przycisk = document.createElement("button");
                przycisk.textContent = "Wybierz ofertę";
                przycisk.addEventListener("click", () => this.wybierzOferte(oferta));
                karta.append(partner, nazwa, opis, cena, przycisk);
                this.listaOfert.append(karta);
            });
    }

    wybierzOferte(oferta) {
        this.wybranaOferta = oferta;
        document.getElementById("nazwaWybranejOferty").textContent = `${oferta.nazwa} – ${oferta.cena} zł`;
        document.getElementById("zakup").hidden = false;
        document.getElementById("potwierdzenie").hidden = true;
        document.getElementById("zakup").scrollIntoView({ behavior: "smooth" });
        document.getElementById("emailKlienta").focus();
    }

    async potwierdzZakup(zdarzenie) {
        zdarzenie.preventDefault();
        if (!this.wybranaOferta || !this.formularzZakupu.reportValidity()) return;
        if (this.trybApi) {
            await this.kupPrzezApi();
            return;
        }
        this.numerZakupu += 1;
        const kontener = document.getElementById("kodyVoucherow");
        kontener.replaceChildren();
        for (let numerKodu = 1; numerKodu <= this.wybranaOferta.kody; numerKodu += 1) {
            const kod = document.createElement("p");
            kod.textContent = `DEMO-${String(this.numerZakupu).padStart(4, "0")}-${String(numerKodu).padStart(2, "0")}`;
            kontener.append(kod);
        }
        document.getElementById("zakup").hidden = true;
        document.getElementById("potwierdzenie").hidden = false;
        document.getElementById("potwierdzenie").scrollIntoView({ behavior: "smooth" });
    }

    async kupPrzezApi() {
        const email = document.getElementById("emailKlienta").value;
        try {
            const odpowiedz = await fetch(`${API_URL}/api/v1/offers/${this.wybranaOferta.id}/purchase`, {
                method: "POST",
                headers: { "Content-Type": "application/json", Accept: "application/json" },
                body: JSON.stringify({ email })
            });
            const dane = await odpowiedz.json().catch(() => ({}));
            if (!odpowiedz.ok) {
                const opis = typeof dane.detail === "string" ? dane.detail : "Niepoprawne dane zakupu.";
                alert(`Zakup nieudany: ${opis}`);
                return;
            }
            const kontener = document.getElementById("kodyVoucherow");
            const kod = document.createElement("p");
            kod.textContent = dane.code;
            kontener.replaceChildren(kod);
            document.getElementById("zakup").hidden = true;
            document.getElementById("potwierdzenie").hidden = false;
            document.getElementById("potwierdzenie").scrollIntoView({ behavior: "smooth" });
        } catch (blad) {
            alert("Nie udało się połączyć z API VoucherHub. Sprawdź, czy backend działa.");
            console.error(blad);
        }
    }

    wrocDoOfert() {
        this.wybranaOferta = null;
        this.formularzZakupu.reset();
        document.getElementById("zakup").hidden = true;
        document.getElementById("potwierdzenie").hidden = true;
        document.getElementById("oferty").scrollIntoView({ behavior: "smooth" });
    }
}

new SklepVoucherow();
