def calculate_grade(marks):
    if not marks:
        return {
            "total": 0,
            "average": 0,
            "grade": "F",
        }

    total = sum(marks)
    average = total / len(marks)

    if average >= 90:
        grade = "A"
    elif average >= 75:
        grade = "B"
    elif average >= 60:
        grade = "C"
    elif average >= 40:
        grade = "D"
    else:
        grade = "F"

    return {
        "total": total,
        "average": average,
        "grade": grade,
    }


def is_prime(number):
    if number <= 1:
        return False
    if number == 2:
        return True
    if number % 2 == 0:
        return False

    divisor = 3
    while divisor * divisor <= number:
        if number % divisor == 0:
            return False
        divisor += 2

    return True


def count_word_frequency(sentence):
    cleaned_sentence = sentence.lower().replace(",", "").replace(".", "")
    words = cleaned_sentence.split()

    frequency = {}
    for word in words:
        frequency[word] = frequency.get(word, 0) + 1

    return frequency


def summarize_expenses(expenses):
    if not expenses:
        return {
            "total": 0,
            "highest_category": None,
            "lowest_category": None,
        }

    total = sum(expenses.values())
    highest_category = max(expenses, key=expenses.get)
    lowest_category = min(expenses, key=expenses.get)

    return {
        "total": total,
        "highest_category": highest_category,
        "lowest_category": lowest_category,
    }


def main():
    marks = [88, 92, 76, 81, 95]
    grade_result = calculate_grade(marks)
    print("Student Grade Calculator")
    print(f"Marks: {marks}")
    print(f"Total: {grade_result['total']}")
    print(f"Average: {grade_result['average']:.2f}")
    print(f"Grade: {grade_result['grade']}")
    print()

    number = 29
    print("Prime Number Checker")
    print(f"{number} is prime: {is_prime(number)}")
    print()

    sentence = "Python is simple, Python is powerful. Simple code matters."
    print("Word Frequency Counter")
    print(f"Sentence: {sentence}")
    print(count_word_frequency(sentence))
    print()

    expenses = {
        "food": 2500,
        "travel": 1800,
        "books": 1200,
        "internet": 900,
    }
    expense_result = summarize_expenses(expenses)
    print("Expense Summary")
    print(f"Expenses: {expenses}")
    print(f"Total expense: {expense_result['total']}")
    print(f"Highest category: {expense_result['highest_category']}")
    print(f"Lowest category: {expense_result['lowest_category']}")


if __name__ == "__main__":
    main()
