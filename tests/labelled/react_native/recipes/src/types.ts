export type RootParams = {
  Home: undefined;
  Recipe: { id: string };
  Search: undefined;
  Settings: undefined;
  Profile: undefined;
  Login: undefined;
};

// a deep link shape, not a navigator: no screen here
export interface Shortcut {
  Admin: { screen: string };
}
