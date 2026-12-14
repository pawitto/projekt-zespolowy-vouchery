import { ApiError, VoucherApi } from "./voucherApi.js";
import { Checkout, VoucherLookup, byId, currency, terms } from "./checkout.js";

const pageSize = 6;

function illustration(offer) {
    if (offer.kind === "SINGLE") {
        const text = (offer.name + " " + offer.description).toLocaleLowerCase("pl");
        if (/masaż|sauna|\bspa\b/.test(text)) return "spa";
        if (/fitness|trening|siłown/.test(text)) return "fitness";
        if (/hotel|nocleg|pobyt|apartament/.test(text)) return "stay";
    }
    return "voucher";
}

class CatalogView {
    constructor(api) {
        this.api = api;
        this.offers = [];
        this.kind = "";
        this.visible = pageSize;
        this.catalog = byId("offers");
        this.partner = byId("partner");
        this.status = byId("status");
        this.checkout = new Checkout(api, () => this.loadOffers());
        this.filters = byId("kinds").querySelectorAll("button");

        for (const button of this.filters) {
            button.addEventListener("click", () => {
                this.kind = button.value;
                this.renderOffers();
            });
        }
        this.partner.addEventListener("change", () => this.renderOffers());
        byId("refresh").addEventListener("click", () => this.loadOffers());
        byId("more").addEventListener("click", () => this.renderOffers(this.visible + pageSize));
    }

    async loadOffers() {
        this.setBusy(true);
        this.catalog.replaceChildren();
        byId("more").hidden = true;
        this.status.textContent = "Pobieranie ofert…";
        try {
            this.offers = await this.api.getOffers();
            this.updatePartners();
            this.renderOffers(this.visible);
        } catch {
            this.offers = [];
            this.status.textContent = "Nie udało się pobrać katalogu. Sprawdź połączenie i odśwież oferty.";
        } finally {
            this.setBusy(false);
        }
    }

    updatePartners() {
        const selected = this.partner.value;
        const partners = new Map();
        for (const offer of this.offers) {
            for (const part of offer.components) {
                partners.set(String(part.partnerId), part.partnerName);
            }
        }
        if (selected && !partners.has(selected)) {
            partners.set(selected, this.partner.selectedOptions[0].text);
        }
        this.partner.replaceChildren(new Option("Wszyscy partnerzy", ""));
        for (const [id, name] of partners) this.partner.add(new Option(name, id));
        this.partner.value = selected;
    }

    setBusy(busy) {
        byId("refresh").disabled = busy;
        this.partner.disabled = busy || !this.offers.length;
        for (const button of this.filters) button.disabled = this.partner.disabled;
        byId("more").disabled = busy;
        for (const button of this.catalog.querySelectorAll("button")) button.disabled = busy;
    }

    renderOffers(visible = pageSize) {
        this.visible = visible;
        for (const button of this.filters) {
            button.setAttribute("aria-pressed", String(button.value === this.kind));
        }
        const partner = this.partner.value;
        const offers = this.offers.filter(offer =>
            (!this.kind || offer.kind === this.kind) &&
            (!partner || offer.components.some(part => String(part.partnerId) === partner))
        );
        this.status.textContent = "";
        if (!this.offers.length) this.status.textContent = "Brak dostępnych ofert.";
        else if (!offers.length) this.status.textContent = "Brak ofert dla wybranych filtrów.";
        this.catalog.replaceChildren();
        for (const offer of offers.slice(0, visible)) {
            this.catalog.append(this.offerCard(offer));
        }
        byId("more").hidden = offers.length <= visible;
    }

    offerCard(offer) {
        const card = byId("card").content.cloneNode(true);
        const single = offer.kind === "SINGLE";
        const first = offer.components[0];
        card.querySelector(".art").classList.add(illustration(offer));
        card.querySelector(".label").textContent = single ? first.partnerName : "Pakiet";
        card.querySelector("h2").textContent = offer.name;
        card.querySelector(".description").textContent = offer.description;
        card.querySelector(".terms").textContent = single ? terms(first) :
            "Liczba usług w pakiecie · " + offer.components.length;
        card.querySelector(".price").textContent = currency.format(offer.price);
        const button = card.querySelector("button");
        button.setAttribute("aria-label", "Szczegóły oferty " + offer.name);
        button.addEventListener("click", () => this.showDetails(offer));
        return card;
    }

    async showDetails(selected) {
        if (this.checkout.resume()) return;
        this.setBusy(true);
        this.status.textContent = "Pobieranie szczegółów…";
        try {
            const offer = await this.api.getOffer(selected.id);
            this.status.textContent = "";
            this.checkout.show(offer, selected.version !== offer.version);
        } catch (error) {
            if (error instanceof ApiError && error.code === "OFFER_NOT_AVAILABLE") {
                await this.loadOffers();
                if (this.offers.length) this.status.textContent = "Wybrana oferta jest już niedostępna.";
                return;
            }
            this.status.textContent = "Nie udało się odczytać bieżących warunków. Odśwież listę ofert.";
        } finally {
            this.setBusy(false);
        }
    }
}

function getApiUrl() {
    const configured = document.documentElement.dataset.apiUrl;
    const override = new URLSearchParams(location.search).get("api");
    const localHosts = ["localhost", "127.0.0.1", "[::1]"];
    if (!override || !localHosts.includes(location.hostname)) return configured;

    const url = new URL(override);
    if (!localHosts.includes(url.hostname) || !["http:", "https:"].includes(url.protocol) ||
        url.username || url.password || url.search || url.hash) {
        throw new Error("Invalid local API address");
    }
    return url.href;
}

try {
    const api = new VoucherApi(getApiUrl());
    new VoucherLookup(api);
    new CatalogView(api).loadOffers();
} catch {
    byId("status").textContent =
        "Nieprawidłowy adres API. Otwórz stronę bez parametru api.";
}
