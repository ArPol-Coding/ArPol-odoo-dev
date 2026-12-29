/** @odoo-module **/

import { roundDecimals } from "@web/core/utils/numbers";

/**
 * Quantité saisie par le visiteur : entier positif, 1 par défaut.
 *
 * @param {string|number} value
 * @returns {number}
 */
export function parseQuantity(value) {
    const quantity = parseInt(value, 10);
    return quantity > 0 ? quantity : 1;
}

/**
 * Palier atteint par une quantité, pour un seul produit.
 *
 * @param {Array<[number, number]>} tiers [quantité minimale, prix unitaire], croissants
 * @param {number[]} cardQuantities quantité minimale de chaque carte du produit, croissantes
 * @param {number} quantity
 * @param {Object} params
 * @param {number} params.referencePrice prix de vente de la fiche produit
 * @param {boolean} params.hasSaving false pour une carte sans ligne de tarif
 * @param {number} params.decimals décimales de la devise
 * @returns {{index: number, unitPrice: number, total: number, saving: number}}
 */
export function computeTier(tiers, cardQuantities, quantity, params) {
    const { referencePrice, hasSaving, decimals } = params;
    const unitPrice = tiers.filter(([min]) => min <= quantity).at(-1)[1];
    const reached = cardQuantities.filter((min) => min <= quantity).length;
    const saving = hasSaving ? roundDecimals(quantity * (referencePrice - unitPrice), decimals) : 0;
    return {
        index: Math.max(reached - 1, 0),
        unitPrice,
        total: roundDecimals(quantity * unitPrice, decimals),
        saving: unitPrice > 0 ? Math.max(saving, 0) : 0,
    };
}
