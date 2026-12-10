import { Button } from 'react-native';

export function LoginScreen({ navigation }) {
  const signIn = () => navigation.reset({ index: 0, routes: [{ name: 'Home' }] });
  return <Button title="Sign in" onPress={signIn} />;
}
