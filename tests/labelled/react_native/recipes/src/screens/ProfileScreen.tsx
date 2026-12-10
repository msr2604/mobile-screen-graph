import { Button, Text, View } from 'react-native';

export function ProfileScreen({ navigation }) {
  return (
    <View>
      <Text>Your profile</Text>
      <Button title="Back" onPress={() => navigation.goBack()} />
    </View>
  );
}
