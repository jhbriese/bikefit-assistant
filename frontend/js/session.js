// Signed-in user (shared by all views).
export const session = {
  user: null,          // {id, username, display_name, role, ...}
  setupRequired: false,
  shop: {},
  get isAdmin() { return this.user?.role === "admin"; },
};
