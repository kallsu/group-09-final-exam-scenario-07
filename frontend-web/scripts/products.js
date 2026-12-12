/** Synthetic shop catalogue (C06). It has the one product code the course fixtures use. */
const PRODUCTS = {
  'P-01': {
    name: 'Canvas tote bag',
    description: 'Synthetic demo product: reusable cotton bag, natural colour.'
  }
};

/** Return the product's name and description, or null for a code we do not sell. */
export function productInfo(code) {
  return Object.hasOwn(PRODUCTS, code ?? '') ? PRODUCTS[code] : null;
}
