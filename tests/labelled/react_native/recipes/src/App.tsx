import { NavigationContainer } from '@react-navigation/native';
import { createNativeStackNavigator } from '@react-navigation/native-stack';
import type { RootParams } from './types';
import { HomeScreen, LoginScreen, ProfileScreen, RecipeScreen, SearchScreen, SettingsScreen } from './screens';

const { Navigator, Screen } = createNativeStackNavigator<RootParams>();

export default function App() {
  return (
    <NavigationContainer>
      <Navigator initialRouteName="Home">
        <Screen name="Home" component={HomeScreen} options={{ title: 'Recipes' }} />
        <Screen name="Recipe" component={RecipeScreen} />
        <Screen name="Search" component={SearchScreen} />
        <Screen name="Settings" component={SettingsScreen} />
        <Screen name="Profile" component={ProfileScreen} />
        <Screen name="Login" component={LoginScreen} />
      </Navigator>
    </NavigationContainer>
  );
}
