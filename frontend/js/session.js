// Angemeldeter Benutzer (gemeinsam genutzt von allen Ansichten).
export const session = {
  user: null,          // {id, username, display_name, role, ...}
  setupRequired: false,
  shop: {},
  get isAdmin() { return this.user?.role === "admin"; },
};
