// Ek page se doosre page tak ek chhota sa paigham (jaise "account ban gaya") le jane ke liye.
// Sirf memory mein rehta hai: reload par khatam, storage mein kuch nahi likha jata.
export interface Flash {
  kind: "account-created";
  email: string;
}

let current: Flash | null = null;

export const setFlash = (f: Flash): void => {
  current = f;
};
export const peekFlash = (): Flash | null => current;
export const clearFlash = (): void => {
  current = null;
};
