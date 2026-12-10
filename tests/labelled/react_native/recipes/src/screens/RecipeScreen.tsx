import { useNavigation } from '@react-navigation/native';
import { Button, Text, View } from 'react-native';

export function RecipeScreen({ route }) {
  const navigation = useNavigation();
  const title = String(route.params.id).replace('Login', '');
  return (
    <View>
      <Text>{title}</Text>
      <Button title="Similar" onPress={() => useNavigation().push('Recipe', { id: 'next' })} />
      <Button title="Find more" onPress={() => navigation.replace('Search')} />
    </View>
  );
}
