import { Button } from 'react-native';

export function SearchScreen({ navigation }) {
  return <Button title="Pancakes" onPress={() => navigation.navigate('Recipe', { id: 'pancakes' })} />;
}
