from app.repositories import book_repository

def get_all_books():
    return book_repository.get_all_books()

def add_book(data):
    # Validate required fields before hitting the database
    if not data.get('title') or not data.get('isbn'):
        raise ValueError("Title and ISBN are required")
    
    return book_repository.add_book(
        isbn=data['isbn'],
        title=data['title'],
        author=data['author'],
        publisher_id=data.get('publisher_id'),
        category_id=data.get('category_id'),
        edition=data.get('edition')
    )

def search_books(query):
    if not query or not query.strip():
        return []
    return book_repository.search_books(query.strip())
    