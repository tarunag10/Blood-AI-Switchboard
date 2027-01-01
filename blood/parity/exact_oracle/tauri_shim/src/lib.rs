pub use tauri_macros_shim::command;

pub struct State<'a, T>(&'a T);

impl<'a, T> std::ops::Deref for State<'a, T> {
    type Target = T;
    fn deref(&self) -> &T { self.0 }
}
