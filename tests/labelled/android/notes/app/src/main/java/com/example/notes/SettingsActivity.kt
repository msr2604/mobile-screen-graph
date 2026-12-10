package com.example.notes

class SettingsActivity : AppCompatActivity() {
    fun about() {
        startActivity(Intent(this, AboutActivity::class.java))
    }

    fun signIn() {
        startActivity(Intent(this, LoginActivity::class.java))
    }
}
