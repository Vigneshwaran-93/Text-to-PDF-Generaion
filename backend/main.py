import os
import json
from document_parsers import parse_list_of_directors, parse_form_48

def main():
    docs_dir = r"C:\Users\vignesh\Documents\Coding_Task_IF\sample_docs"
    
    # 1. Parse List of Directors
    list_of_directors_path = os.path.join(docs_dir, "List_of_Directors.pdf")
    print(f"Parsing {list_of_directors_path}...")
    try:
        directors_data = parse_list_of_directors(list_of_directors_path)
        print("\n--- List of Directors Fields (JSON) ---")
        print(json.dumps(directors_data.model_dump(), indent=2))
    except Exception as e:
        print(f"Error parsing List of Directors: {e}")
        
    print("\n" + "="*50 + "\n")
    
    # 2. Parse Form 48
    form_48_path = os.path.join(docs_dir, "form_48.pdf")
    print(f"Parsing {form_48_path}...")
    try:
        form_48_data = parse_form_48(form_48_path)
        print("\n--- Form 48 Fields (JSON) ---")
        print(json.dumps(form_48_data.model_dump(), indent=2))
    except Exception as e:
        print(f"Error parsing Form 48: {e}")

if __name__ == "__main__":
    main()
