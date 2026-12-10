import { StackActions } from '@react-navigation/native';
import { Button, View } from 'react-native';

export function SettingsScreen({ navigation }) {
  return (
    <View>
      <Button title="Profile" onPress={() => navigation.navigate('Profile')} />
      <Button title="Sign out" onPress={() => navigation.dispatch(StackActions.replace('Login'))} />
    </View>
  );
}
