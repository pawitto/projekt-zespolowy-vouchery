import { ApiError, codePattern } from "./voucherApi.js";

const currency = new Intl.NumberFormat("pl-PL", { style: "currency", currency: "PLN" });
const plurals = new Intl.PluralRules("pl-PL");
const byId = id => document.getElementById(id);

function terms(part) {
    const uses = { one: "użycie", few: "użycia", many: "użyć" };
    const period = part.validityDays === 1 ? "1 dzień" : part.validityDays + " dni";
    return part.maxUses + " " + uses[plurals.select(part.maxUses)] + " · " + period + " od zakupu";
}

export { byId, currency, terms };

const localTime = new Intl.DateTimeFormat("pl-PL", {
    dateStyle: "long", timeStyle: "medium", timeZone: "Europe/Warsaw"
});
const statuses = {
    ACTIVE: "Aktywny", USED: "Wykorzystany", EXPIRED: "Wygasły", CANCELLED: "Anulowany"
};

function voucherCard(voucher) {
    const card = document.createElement("section");
    card.className = "voucher";
    const title = document.createElement("strong");
    title.textContent = [voucher.partnerName, voucher.name].filter(Boolean).join(" · ");
    const code = document.createElement("code");
    code.textContent = voucher.code;
    const state = document.createElement("p");
    state.textContent = statuses[voucher.status];
    if (voucher.status === "ACTIVE") {
        state.textContent += " · Pozostało " + voucher.remainingUses + " z " + voucher.maxUses;
    } else {
        state.textContent += " · Wykorzystano " + voucher.usedCount + " z " + voucher.maxUses;
    }
    const expiry = document.createElement("p");
    expiry.textContent = "Termin ważności " + localTime.format(new Date(voucher.expiresAt));
    card.append(title, code, state, expiry);
    return card;
}

export class Checkout {
    constructor(api, refreshCatalog) {
        this.api = api;
        this.refreshCatalog = refreshCatalog;
        this.catalogChanged = false;
        this.dialog = byId("orderDialog");
        this.close = this.dialog.querySelector(".close");
        this.form = byId("orderForm");
        this.buy = byId("buy");
        this.email = byId("email");
        this.notice = byId("orderNotice");
        this.storageKey = "voucherhub.pending." + api.baseUrl;
        this.pending = null;
        try {
            this.pending = JSON.parse(sessionStorage.getItem(this.storageKey));
        } catch {
            // Browsers can disable session storage. In that case the open page retains the request.
        }
        byId("pending").hidden = !this.pending;
        byId("resume").addEventListener("click", () => this.resume());
        this.form.addEventListener("submit", event => this.submit(event));
        this.dialog.addEventListener("cancel", event => {
            if (this.buy.disabled) event.preventDefault();
        });
        this.dialog.addEventListener("close", () => {
            this.form.reset();
            byId("receiptCodes").replaceChildren();
            if (this.catalogChanged) {
                this.catalogChanged = false;
                this.refreshCatalog();
            }
        });
        byId("printReceipt").addEventListener("click", () => window.print());
    }

    remember(order) {
        this.pending = order;
        byId("pending").hidden = !order;
        try {
            if (order) sessionStorage.setItem(this.storageKey, JSON.stringify(order));
            else sessionStorage.removeItem(this.storageKey);
        } catch {
            // Retrying without a reload still uses the original key.
        }
    }

    resume() {
        if (!this.pending) return false;
        if (this.buy.disabled) return true;
        this.show(this.pending.offer);
        this.email.value = this.pending.email;
        this.showRetry();
        return true;
    }

    show(offer, changed = false) {
        this.offer = offer;
        this.catalogChanged ||= changed;
        byId("orderPanel").hidden = false;
        byId("receiptPanel").hidden = true;
        byId("type").textContent = offer.kind === "SINGLE" ? "Voucher" : "Pakiet";
        byId("title").textContent = offer.name;
        byId("description").textContent = offer.description;
        byId("price").textContent = currency.format(offer.price);
        const list = byId("components");
        list.replaceChildren();
        for (const part of offer.components) {
            const row = document.createElement("li");
            const title = document.createElement("strong");
            title.textContent = part.partnerName + " · " + part.name;
            row.append(title, terms(part) + " · " + currency.format(part.price));
            list.append(row);
        }
        byId("newTerms").hidden = !changed;
        byId("acceptChanges").required = changed;
        byId("acceptChanges").checked = false;
        this.buy.hidden = false;
        this.email.readOnly = false;
        this.buy.textContent = "Kupuję za " + currency.format(offer.price);
        this.notice.textContent = changed ?
            "Warunki oferty się zmieniły. Sprawdź aktualną cenę i zasady przed potwierdzeniem zakupu." : "";
        if (!this.dialog.open) this.dialog.showModal();
        this.focusTitle();
    }

    focusTitle() {
        this.dialog.scrollTop = 0;
        byId("title").focus();
    }

    setBusy(busy) {
        this.close.disabled = this.buy.disabled = this.email.disabled = busy;
        byId("acceptChanges").disabled = busy;
    }

    async submit(event) {
        event.preventDefault();
        if (this.buy.disabled || byId("orderPanel").hidden || this.buy.hidden || !this.form.reportValidity()) return;
        if (!this.pending) {
            this.remember({ key: crypto.randomUUID(), offer: this.offer, email: this.email.value.trim() });
        }
        this.setBusy(true);
        this.notice.textContent = "Oczekiwanie na potwierdzenie…";
        try {
            const receipt = await this.api.purchase(this.pending);
            this.showReceipt(receipt);
            this.remember(null);
            this.form.reset();
        } catch (error) {
            await this.handleError(error);
        } finally {
            this.setBusy(false);
        }
    }

    async handleError(error) {
        if (!(error instanceof ApiError) || !["OFFER_CHANGED", "OFFER_NOT_AVAILABLE",
            "VALIDATION_ERROR", "IDEMPOTENCY_CONFLICT"].includes(error.code)) {
            this.showRetry();
            return;
        }
        this.remember(null);
        this.email.readOnly = false;
        if (error.code === "VALIDATION_ERROR") {
            this.notice.textContent = "Sprawdź adres e-mail i ponownie potwierdź zakup.";
            this.buy.textContent = "Kupuję za " + currency.format(this.offer.price);
            return;
        }
        this.buy.hidden = true;
        this.catalogChanged ||= ["OFFER_CHANGED", "OFFER_NOT_AVAILABLE"].includes(error.code);
        if (error.code === "OFFER_CHANGED") {
            try {
                const current = await this.api.getOffer(this.offer.id);
                this.show(current, true);
            } catch {
                this.notice.textContent = "Warunki się zmieniły. Katalog odświeży się po zamknięciu okna.";
            }
        } else if (error.code === "OFFER_NOT_AVAILABLE") {
            this.notice.textContent = "Oferta jest niedostępna. Katalog odświeży się po zamknięciu okna.";
        } else {
            this.notice.textContent = "Nie można potwierdzić tego zakupu. Skontaktuj się z operatorem przed kolejną próbą.";
        }
    }

    showRetry() {
        byId("newTerms").hidden = true;
        byId("acceptChanges").required = false;
        this.email.readOnly = true;
        this.notice.textContent = "Brak potwierdzenia. Ponów to samo żądanie, aby odzyskać wynik bez tworzenia drugiego zakupu.";
        this.buy.textContent = "Ponów to samo żądanie";
    }

    showReceipt(receipt) {
        byId("receiptCodes").replaceChildren(...receipt.vouchers.map(voucherCard));
        this.notice.textContent = "";
        byId("purchaseSummary").textContent = this.offer.name + " · " + currency.format(receipt.totalPaid);
        byId("orderPanel").hidden = true;
        byId("receiptPanel").hidden = false;
        byId("type").textContent = "Transakcja nr " + receipt.transactionId;
        byId("title").textContent = "Zakup potwierdzony";
        this.focusTitle();
    }
}

export class VoucherLookup {
    constructor(api) {
        this.api = api;
        this.dialog = byId("lookupDialog");
        this.form = byId("lookupForm");
        this.code = byId("code");
        this.result = byId("lookupResult");
        this.notice = byId("lookupNotice");
        this.submit = this.form.querySelector("button");
        byId("openLookup").addEventListener("click", () => this.dialog.showModal());
        this.form.addEventListener("submit", event => this.check(event));
        this.code.addEventListener("input", () => this.clear());
        this.dialog.addEventListener("close", () => {
            this.form.reset();
            this.clear();
        });
    }

    clear() {
        this.notice.textContent = "";
        this.result.replaceChildren();
    }

    get currentCode() {
        return this.code.value.trim().toUpperCase();
    }

    async check(event) {
        event.preventDefault();
        if (this.submit.disabled) return;
        this.clear();
        const code = this.currentCode;
        if (!codePattern.test(code)) {
            this.notice.textContent = "Wpisz kod w formacie VH-XXXX-XXXX-XXXX bez liter I, L, O i cyfr 0, 1.";
            return;
        }
        this.code.readOnly = this.submit.disabled = true;
        this.notice.textContent = "Sprawdzanie kodu…";
        try {
            const voucher = await this.api.checkVoucher(code);
            if (this.dialog.open && this.currentCode === code) {
                this.notice.textContent = "";
                this.result.append(voucherCard(voucher));
            }
        } catch (error) {
            if (this.dialog.open && this.currentCode === code) {
                this.notice.textContent = error.code === "VOUCHER_NOT_FOUND" ?
                    "Nie znaleziono takiego kodu." : "Nie udało się sprawdzić kodu. Spróbuj ponownie.";
            }
        } finally {
            this.code.readOnly = this.submit.disabled = false;
        }
    }
}
