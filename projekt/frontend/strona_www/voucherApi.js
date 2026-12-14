export const codePattern = /^VH(-[A-HJKMNP-Z2-9]{4}){3}$/;

function isPositiveInteger(value) {
    return Number.isSafeInteger(value) && value > 0;
}

function isPrice(value) {
    return typeof value === "string" && /^\d+\.\d{2}$/.test(value) && Number(value) > 0;
}

export class ApiError extends Error {
    constructor(code) {
        super(code);
        this.code = code;
    }
}

export class VoucherApi {
    constructor(baseUrl) {
        this.baseUrl = baseUrl.replace(/\/+$/, "") + "/api/v2";
    }

    async request(path, options = {}) {
        const response = await fetch(this.baseUrl + path, {
            cache: "no-store",
            redirect: "error",
            signal: AbortSignal.timeout(15000),
            ...options
        });
        const data = await response.json();
        if (!response.ok) throw new ApiError(data.code);
        if (response.status !== (options.method === "POST" ? 201 : 200)) {
            throw new Error("Nieoczekiwany wynik operacji.");
        }
        return data;
    }

    async getOffers() {
        const offers = [];
        while (true) {
            const page = await this.request("/offers?limit=100&offset=" + offers.length);
            if (!Array.isArray(page.items) || !Number.isSafeInteger(page.total) || page.total < 0) {
                throw new Error("Nieprawidłowy katalog.");
            }
            offers.push(...page.items.map(VoucherApi.parseOffer));
            if (!page.items.length || offers.length >= page.total) break;
        }
        if (new Set(offers.map(offer => offer.id)).size !== offers.length) {
            throw new Error("Katalog zmienił się w czasie pobierania.");
        }
        return offers;
    }

    async getOffer(id) {
        const offer = VoucherApi.parseOffer(await this.request("/offers/" + id));
        if (offer.id !== id) throw new Error("Niezgodny numer oferty.");
        return offer;
    }

    async purchase({ offer, email, key }) {
        const data = await this.request("/offers/" + offer.id + "/purchase", {
            method: "POST",
            headers: { "Content-Type": "application/json", "Idempotency-Key": key },
            body: JSON.stringify({ email, version: offer.version })
        });
        if (data.channel !== "WWW" || data.status !== "PAID" || data.kind !== offer.kind ||
            !isPositiveInteger(data.transaction_id) || data.offer_id !== offer.id ||
            data.total_paid !== offer.price || !Array.isArray(data.vouchers) ||
            data.vouchers.length !== offer.components.length) {
            throw new Error("Niekompletne potwierdzenie.");
        }

        const parts = new Map(offer.components.map(part => [part.offerId, part]));
        const codes = new Set();
        const vouchers = data.vouchers.map(item => {
            const voucher = VoucherApi.parseVoucher(item);
            const part = parts.get(voucher.offerId);
            if (!part || part.partnerId !== voucher.partnerId || part.maxUses !== voucher.maxUses ||
                voucher.status !== "ACTIVE" || voucher.usedCount !== 0 || codes.has(voucher.code)) {
                throw new Error("Niekompletne potwierdzenie.");
            }
            parts.delete(voucher.offerId);
            codes.add(voucher.code);
            return { ...voucher, partnerName: part.partnerName };
        });
        return { transactionId: data.transaction_id, totalPaid: data.total_paid, vouchers };
    }

    async checkVoucher(code) {
        const data = await this.request("/vouchers/" + encodeURIComponent(code));
        const voucher = VoucherApi.parseVoucher(data);
        if (voucher.code !== code) throw new Error("Niezgodny kod.");
        return voucher;
    }

    static parseVoucher(item) {
        const { code, name, status, offer_id: offerId, partner_id: partnerId,
            max_uses: maxUses, used_count: usedCount, remaining_uses: remainingUses,
            expires_at: expiresAt } = item;
        if (typeof code !== "string" || !codePattern.test(code) || typeof name !== "string" ||
            !isPositiveInteger(offerId) || !isPositiveInteger(partnerId) ||
            !["ACTIVE", "USED", "EXPIRED", "CANCELLED"].includes(status) ||
            !isPositiveInteger(maxUses) || !Number.isInteger(usedCount) ||
            usedCount < 0 || usedCount > maxUses || remainingUses !== maxUses - usedCount ||
            !Number.isFinite(Date.parse(expiresAt))) {
            throw new Error("Nieprawidłowe dane vouchera.");
        }
        return { code, name, status, offerId, partnerId, maxUses, usedCount, remainingUses, expiresAt };
    }

    static parseOffer(item) {
        const { id, version, kind, name, description, price } = item;
        if (!isPositiveInteger(id) || !isPositiveInteger(version) || !isPrice(price) ||
            typeof name !== "string" || typeof description !== "string" ||
            !["SINGLE", "PACKAGE"].includes(kind) || !Array.isArray(item.components) ||
            (kind === "SINGLE" ? item.components.length !== 1 : item.components.length < 2)) {
            throw new Error("Nieprawidłowe dane oferty.");
        }
        const components = item.components.map(part => ({
            offerId: part.offer_id,
            partnerId: part.partner_id,
            partnerName: part.partner_name,
            name: part.name,
            price: part.price,
            validityDays: part.validity_days,
            maxUses: part.max_uses
        }));
        if (components.some(part => !isPositiveInteger(part.offerId) || !isPositiveInteger(part.partnerId) ||
            typeof part.name !== "string" || typeof part.partnerName !== "string" ||
            !isPositiveInteger(part.validityDays) || !isPositiveInteger(part.maxUses) || !isPrice(part.price))) {
            throw new Error("Nieprawidłowe warunki oferty.");
        }
        return { id, version, kind, name, description, price, components };
    }
}
