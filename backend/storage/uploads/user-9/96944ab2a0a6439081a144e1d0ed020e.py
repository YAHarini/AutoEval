from abc import ABC, abstractmethod


# Question 1: Class and Object
class Student:
    def __init__(self, name, roll_no, marks):
        self.name = name
        self.roll_no = roll_no
        self.marks = marks

    def display_details(self):
        print(f"Name: {self.name}")
        print(f"Roll No: {self.roll_no}")
        print(f"Marks: {self.marks}")


student1 = Student("Aarav", 101, 88)
student1.display_details()

print("-" * 40)


# Question 2: Constructor
class Book:
    def __init__(self, title, author, price):
        self.title = title
        self.author = author
        self.price = price

    def get_book_info(self):
        return f"Title: {self.title}, Author: {self.author}, Price: {self.price}"


book1 = Book("Python Basics", "R. Sharma", 450)
print(book1.get_book_info())

print("-" * 40)


# Question 3: Instance Method
class Rectangle:
    def __init__(self, length, width):
        self.length = length
        self.width = width

    def area(self):
        return self.length * self.width

    def perimeter(self):
        return 2 * (self.length + self.width)


rectangle1 = Rectangle(10, 5)
print("Area:", rectangle1.area())
print("Perimeter:", rectangle1.perimeter())

print("-" * 40)


# Question 4: Inheritance
class Vehicle:
    def start(self):
        print("Vehicle started")


class Car(Vehicle):
    def drive(self):
        print("Car is driving")


car1 = Car()
car1.start()
car1.drive()

print("-" * 40)


# Question 5: Method Overriding
class Animal:
    def sound(self):
        print("Animal makes a sound")


class Dog(Animal):
    def sound(self):
        print("Dog barks")


dog1 = Dog()
dog1.sound()

print("-" * 40)


# Question 6: Encapsulation
class BankAccount:
    def __init__(self, account_holder, balance):
        self.account_holder = account_holder
        self.__balance = balance

    def deposit(self, amount):
        if amount > 0:
            self.__balance += amount
            print(f"Deposited: {amount}")
        else:
            print("Invalid deposit amount")

    def withdraw(self, amount):
        if amount <= 0:
            print("Invalid withdrawal amount")
        elif amount <= self.__balance:
            self.__balance -= amount
            print(f"Withdrawn: {amount}")
        else:
            print("Insufficient balance")

    def get_balance(self):
        return self.__balance


account1 = BankAccount("Priya", 5000)
account1.deposit(1500)
account1.withdraw(2000)
print("Current Balance:", account1.get_balance())

print("-" * 40)


# Question 7: Class Variable
class Employee:
    company_name = "TechCorp"

    def __init__(self, name, salary):
        self.name = name
        self.salary = salary

    def display_employee(self):
        print(f"Name: {self.name}")
        print(f"Salary: {self.salary}")
        print(f"Company: {Employee.company_name}")


employee1 = Employee("Rahul", 40000)
employee1.display_employee()

print("-" * 40)


# Question 8: Static Method
class TemperatureConverter:
    @staticmethod
    def celsius_to_fahrenheit(celsius):
        return (celsius * 9 / 5) + 32


print("25 Celsius in Fahrenheit:", TemperatureConverter.celsius_to_fahrenheit(25))

print("-" * 40)


# Question 9: Abstraction
class Shape(ABC):
    @abstractmethod
    def area(self):
        pass


class Circle(Shape):
    def __init__(self, radius):
        self.radius = radius

    def area(self):
        return 3.14 * self.radius * self.radius


circle1 = Circle(7)
print("Circle Area:", circle1.area())

print("-" * 40)


# Question 10: Polymorphism
class Cat:
    def speak(self):
        return "Meow"


class Cow:
    def speak(self):
        return "Moo"


def animal_sound(animal):
    print(animal.speak())


cat1 = Cat()
cow1 = Cow()
animal_sound(cat1)
animal_sound(cow1)
