package com.example.notes

class NoteActivity : AppCompatActivity() {
    fun onDelete() {
        DeleteDialog().show(supportFragmentManager, "delete")
    }

    companion object {
        fun newIntent(context: Context, id: Long) =
            Intent(context, NoteActivity::class.java).putExtra("id", id)
    }
}
