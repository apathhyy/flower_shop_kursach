from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, authenticate
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import JsonResponse
from .models import Category, Product, Cart, CartItem, Order, Review
from .forms import RegisterForm


def index(request):
    """Главная страница"""
    products = Product.objects.all()[:8]
    return render(request, 'shop/index.html', {'products': products})


def products(request):
    """Каталог товаров с поиском и фильтрацией"""
    products_list = Product.objects.all()
    categories = Category.objects.all()

    # Поиск по названию
    search_query = request.GET.get('search', '')
    if search_query:
        products_list = products_list.filter(name__icontains=search_query)

    # Фильтр по категории
    category_id = request.GET.get('category')
    if category_id:
        products_list = products_list.filter(category_id=category_id)

    # Фильтр по цене
    price_min = request.GET.get('price_min', '')
    price_max = request.GET.get('price_max', '')

    if price_min:
        products_list = products_list.filter(price__gte=float(price_min))
    if price_max:
        products_list = products_list.filter(price__lte=float(price_max))

    # Сортировка
    sort_by = request.GET.get('sort', '')
    if sort_by == 'price_asc':
        products_list = products_list.order_by('price')
    elif sort_by == 'price_desc':
        products_list = products_list.order_by('-price')
    elif sort_by == 'name_asc':
        products_list = products_list.order_by('name')
    else:
        products_list = products_list.order_by('-id')

    context = {
        'products': products_list,
        'categories': categories,
        'search_query': search_query,
        'selected_category': int(category_id) if category_id else None,
        'price_min': price_min,
        'price_max': price_max,
        'sort_by': sort_by,
    }
    return render(request, 'shop/products.html', context)


def product_detail(request, product_id):
    """Страница товара с отзывами"""
    product = get_object_or_404(Product, id=product_id)
    related_products = Product.objects.filter(category=product.category).exclude(id=product_id)[:4]
    reviews = Review.objects.filter(product=product)

    # Средний рейтинг
    avg_rating = 0
    if reviews.exists():
        avg_rating = sum(r.rating for r in reviews) / reviews.count()

    # Обработка добавления отзыва
    if request.method == 'POST' and request.user.is_authenticated:
        rating = int(request.POST.get('rating', 0))
        comment = request.POST.get('comment', '')
        if rating > 0 and comment:
            Review.objects.create(
                product=product,
                user=request.user,
                rating=rating,
                comment=comment
            )
            messages.success(request, 'Спасибо за ваш отзыв!')
            return redirect('shop:product_detail', product_id=product.id)

    context = {
        'product': product,
        'related_products': related_products,
        'reviews': reviews,
        'avg_rating': round(avg_rating, 1),
    }
    return render(request, 'shop/product_detail.html', context)


def register(request):
    """Регистрация пользователя"""
    if request.method == 'POST':
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, 'Регистрация успешна! Добро пожаловать!')
            return redirect('shop:index')
        else:
            messages.error(request, 'Ошибка регистрации. Проверьте введённые данные.')
    else:
        form = RegisterForm()
    return render(request, 'shop/register.html', {'form': form})


def user_login(request):
    """Вход в аккаунт"""
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            messages.success(request, f'Добро пожаловать, {username}!')
            return redirect('shop:index')
        else:
            messages.error(request, 'Неверное имя пользователя или пароль')
    return render(request, 'shop/login.html')


@login_required
def user_logout(request):
    """Выход из аккаунта"""
    from django.contrib.auth import logout
    logout(request)
    messages.info(request, 'Вы вышли из аккаунта')
    return redirect('shop:index')


@login_required
def profile(request):
    """Личный кабинет с историей заказов"""
    orders = Order.objects.filter(user=request.user).order_by('-created_at')
    return render(request, 'shop/profile.html', {'orders': orders})


@login_required
def add_to_cart(request, product_id):
    """Добавление товара в корзину"""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Method not allowed'})

    product = get_object_or_404(Product, id=product_id)
    cart, _ = Cart.objects.get_or_create(user=request.user)
    cart_item, created = CartItem.objects.get_or_create(cart=cart, product=product)

    if not created:
        cart_item.quantity += 1
        cart_item.save()

    return JsonResponse({
        'success': True,
        'cart_count': cart.total_items()
    })


@login_required
def view_cart(request):
    """Просмотр корзины (только для авторизованных)"""
    cart, _ = Cart.objects.get_or_create(user=request.user)
    cart_items = cart.items.all()
    total = cart.total_price()

    context = {
        'cart_items': cart_items,
        'total': total,
    }
    return render(request, 'shop/cart.html', context)


@login_required
def update_cart(request, item_id):
    """Обновление количества товара (+1/-1)"""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Method not allowed'})

    try:
        cart_item = get_object_or_404(CartItem, id=item_id, cart__user=request.user)
        delta = int(request.POST.get('delta', 0))

        cart_item.quantity += delta
        if cart_item.quantity <= 0:
            cart_item.delete()
            new_qty = 0
            item_total = 0
        else:
            cart_item.save()
            new_qty = cart_item.quantity
            item_total = float(cart_item.product.price * new_qty)

        cart = Cart.objects.get(user=request.user)
        return JsonResponse({
            'success': True,
            'new_quantity': new_qty,
            'item_total': item_total,
            'cart_total': float(cart.total_price()),
            'cart_count': cart.total_items()
        })
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})


@login_required
def remove_from_cart(request, item_id):
    """Удаление товара из корзины"""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Method not allowed'})

    try:
        cart_item = get_object_or_404(CartItem, id=item_id, cart__user=request.user)
        cart_item.delete()
        cart = Cart.objects.get(user=request.user)
        return JsonResponse({
            'success': True,
            'cart_total': float(cart.total_price()),
            'cart_count': cart.total_items()
        })
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})


@login_required
def checkout(request):
    """Оформление заказа"""
    cart = Cart.objects.get(user=request.user)
    cart_items = cart.items.all()

    if not cart_items:
        messages.warning(request, 'Корзина пуста')
        return redirect('shop:products')

    if request.method == 'POST':
        address = request.POST.get('address')
        phone = request.POST.get('phone')

        if address and phone:
            order = Order.objects.create(
                user=request.user,
                total=cart.total_price(),
                address=address,
                phone=phone,
                status='pending'
            )
            cart_items.delete()
            messages.success(request, f'Заказ #{order.id} оформлен!')
            return redirect('shop:profile')
        else:
            messages.error(request, 'Заполните все поля')

    context = {
        'cart_items': cart_items,
        'total': cart.total_price(),
    }
    return render(request, 'shop/checkout.html', context)