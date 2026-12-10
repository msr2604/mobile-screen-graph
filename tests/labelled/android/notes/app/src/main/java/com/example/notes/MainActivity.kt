package com.example.notes

class MainActivity : AppCompatActivity() {
    fun onNoteTapped(id: Long) {
        startActivity(NoteActivity.newIntent(this, id))
    }

    override fun onOptionsItemSelected(item: MenuItem): Boolean {
        when (item.itemId) {
            R.id.search -> startActivity(Intent(this, SearchActivity::class.java))
            R.id.settings -> startActivity(Intent(this, SettingsActivity::class.java))
            R.id.debug -> startActivity(Intent(this, DebugActivity::class.java))
        }
        return true
    }
    // startActivity(Intent(this, OldActivity::class.java)) was removed
}
